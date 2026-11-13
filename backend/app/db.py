"""SQLite 連線與資料存取（WAL、foreign_keys 開啟）與有序遷移（PRAGMA user_version）。"""
import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Iterator

from . import config

log = logging.getLogger(__name__)

PROCESSING = ("queued", "transcribing", "summarizing")

# ---------------------------------------------------------------------------
# 遷移：依序執行，每一步在單一交易內完成，失敗整步回滾；已套用的不會重跑。
# 1 = P0 原始資料表；2 = 逐字稿優先輸出、逐字稿輸入、刪除與音檔保留所需欄位。
# ---------------------------------------------------------------------------

def _m1_p0_baseline(c: sqlite3.Connection) -> None:
    for stmt in (
        """CREATE TABLE IF NOT EXISTS meetings (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            meeting_date TEXT NOT NULL,
            participants TEXT NOT NULL DEFAULT '[]',
            audio_path TEXT NOT NULL,
            duration_sec REAL,
            status TEXT NOT NULL,
            failed_stage TEXT,
            error_message TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS transcript_segments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            idx INTEGER NOT NULL,
            start_sec REAL NOT NULL,
            end_sec REAL NOT NULL,
            speaker TEXT,
            text TEXT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_segments_meeting ON transcript_segments(meeting_id, idx)",
        """CREATE TABLE IF NOT EXISTS summaries (
            meeting_id TEXT PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
            overview TEXT NOT NULL,
            key_points TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS action_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            owner TEXT NOT NULL DEFAULT '未指定',
            task TEXT NOT NULL,
            due TEXT,
            is_done INTEGER NOT NULL DEFAULT 0,
            source_sec REAL NOT NULL DEFAULT 0
        )""",
        """CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            source_sec REAL NOT NULL DEFAULT 0
        )""",
    ):
        c.execute(stmt)


def _m2_transcript_first(c: sqlite3.Connection) -> None:
    for stmt in (
        "ALTER TABLE meetings ADD COLUMN input_type TEXT NOT NULL DEFAULT 'audio'",
        "ALTER TABLE meetings ADD COLUMN keep_audio INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE meetings ADD COLUMN want_summary INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE meetings ADD COLUMN audio_deleted_at TEXT",
        "ALTER TABLE meetings ADD COLUMN has_timestamps INTEGER NOT NULL DEFAULT 1",
        "ALTER TABLE meetings ADD COLUMN transcript_complete INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE meetings ADD COLUMN chunks_total INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE meetings ADD COLUMN chunks_done INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE action_items ADD COLUMN source_idx INTEGER",
        "ALTER TABLE decisions ADD COLUMN source_idx INTEGER",
        "CREATE INDEX IF NOT EXISTS idx_meetings_order ON meetings(meeting_date, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_meetings_status ON meetings(status)",
        # P0 的舊資料：已有逐字稿且摘要階段已開始或完成者，逐字稿視為完整
        """UPDATE meetings SET transcript_complete = 1
           WHERE EXISTS (SELECT 1 FROM transcript_segments s WHERE s.meeting_id = meetings.id)
             AND (status IN ('done', 'summarizing') OR failed_stage = 'summarizing')""",
    ):
        c.execute(stmt)


MIGRATIONS: list[Callable[[sqlite3.Connection], None]] = [_m1_p0_baseline, _m2_transcript_first]


def migrate(conn: sqlite3.Connection) -> int:
    """套用尚未執行的遷移（conn 必須是 isolation_level=None）。回傳目前版本。"""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for target, fn in enumerate(MIGRATIONS, start=1):
        if target <= version:
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            fn(conn)
            conn.execute(f"PRAGMA user_version = {target}")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            log.error("資料庫遷移 %d 失敗，已回滾", target)
            raise
        log.info("資料庫已遷移到版本 %d", target)
        version = target
    return version


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """每次操作一條連線；區塊正常結束 commit，例外時 rollback。"""
    conn = sqlite3.connect(config.db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    for d in (config.DATA_DIR, config.audio_dir(), config.tmp_dir()):
        d.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.db_path(), timeout=30, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        migrate(conn)
    finally:
        conn.close()


# ---------- meetings ----------

_BOOL_COLS = ("keep_audio", "want_summary", "has_timestamps", "transcript_complete")


def _meeting_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["participants"] = json.loads(d["participants"] or "[]")
    for k in _BOOL_COLS:
        d[k] = bool(d[k])
    return d


def create_meeting(
    *, id: str, title: str, meeting_date: str, participants: list[str],
    audio_path: str, duration_sec: float | None,
    input_type: str = "audio", keep_audio: bool = True, want_summary: bool = True,
    has_timestamps: bool = True, segments: list[dict[str, Any]] | None = None,
) -> None:
    """建立會議。逐字稿輸入時 segments 與會議同一個交易寫入，且逐字稿視為已完整。"""
    now = now_iso()
    with connect() as c:
        c.execute(
            "INSERT INTO meetings (id, title, meeting_date, participants, audio_path, duration_sec,"
            " status, created_at, updated_at, input_type, keep_audio, want_summary, has_timestamps,"
            " transcript_complete) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (id, title, meeting_date, json.dumps(participants, ensure_ascii=False), audio_path,
             duration_sec, "queued", now, now, input_type, int(keep_audio), int(want_summary),
             int(has_timestamps), int(segments is not None)),
        )
        if segments is not None:
            _insert_segments(c, id, segments, base_idx=0)


def get_meeting(meeting_id: str) -> dict[str, Any] | None:
    with connect() as c:
        row = c.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
    return None if row is None else _meeting_dict(row)


def list_meetings(*, limit: int, offset: int, status: str | None) -> tuple[list[dict[str, Any]], int]:
    where, params = "", []
    if status:
        where, params = "WHERE m.status = ?", [status]
    with connect() as c:
        total = c.execute(f"SELECT COUNT(*) FROM meetings m {where}", params).fetchone()[0]
        rows = c.execute(
            "SELECT m.*,"
            " (SELECT COUNT(*) FROM action_items a WHERE a.meeting_id = m.id) AS action_total,"
            " (SELECT COUNT(*) FROM action_items a WHERE a.meeting_id = m.id AND a.is_done = 1) AS action_done"
            f" FROM meetings m {where} ORDER BY m.meeting_date DESC, m.created_at DESC, m.id DESC"
            " LIMIT ? OFFSET ?", [*params, limit, offset],
        ).fetchall()
    return [_meeting_dict(r) for r in rows], total


def count_queued() -> int:
    with connect() as c:
        return c.execute("SELECT COUNT(*) FROM meetings WHERE status='queued'").fetchone()[0]


def update_meeting_fields(
    meeting_id: str, *, title: str | None = None, meeting_date: str | None = None,
    participants: list[str] | None = None,
) -> None:
    sets, params = ["updated_at=?"], [now_iso()]
    if title is not None:
        sets.append("title=?")
        params.append(title)
    if meeting_date is not None:
        sets.append("meeting_date=?")
        params.append(meeting_date)
    if participants is not None:
        sets.append("participants=?")
        params.append(json.dumps(participants, ensure_ascii=False))
    params.append(meeting_id)
    with connect() as c:
        c.execute(f"UPDATE meetings SET {', '.join(sets)} WHERE id=?", params)


def delete_meeting(meeting_id: str) -> str:
    """刪除會議與全部衍生資料（外鍵級聯）。回傳音檔路徑（可能為空字串），由呼叫端刪檔。"""
    with connect() as c:
        row = c.execute("SELECT audio_path FROM meetings WHERE id=?", (meeting_id,)).fetchone()
        c.execute("DELETE FROM meetings WHERE id=?", (meeting_id,))
    return row["audio_path"] if row else ""


def mark_audio_deleted(meeting_id: str) -> None:
    now = now_iso()
    with connect() as c:
        c.execute("UPDATE meetings SET audio_path='', audio_deleted_at=?, updated_at=? WHERE id=?",
                  (now, now, meeting_id))


def all_audio_paths() -> set[str]:
    with connect() as c:
        rows = c.execute("SELECT audio_path FROM meetings WHERE audio_path != ''").fetchall()
    return {r["audio_path"] for r in rows}


def set_status(
    meeting_id: str, status: str, *, duration_sec: float | None = None,
    clear_error: bool = False,
) -> None:
    sets = ["status=?", "updated_at=?"]
    params: list[Any] = [status, now_iso()]
    if clear_error:
        sets += ["failed_stage=NULL", "error_message=NULL"]
    if duration_sec is not None:
        sets.append("duration_sec=?")
        params.append(duration_sec)
    params.append(meeting_id)
    with connect() as c:
        c.execute(f"UPDATE meetings SET {', '.join(sets)} WHERE id=?", params)


def request_summary(meeting_id: str) -> None:
    """使用者要求產生摘要（逐字稿已完成、尚未摘要的會議）。"""
    with connect() as c:
        c.execute("UPDATE meetings SET want_summary=1, status='summarizing', failed_stage=NULL,"
                  " error_message=NULL, updated_at=? WHERE id=?", (now_iso(), meeting_id))


def fail_meeting(meeting_id: str, stage: str, message: str) -> None:
    with connect() as c:
        c.execute(
            "UPDATE meetings SET status='failed', failed_stage=?, error_message=?,"
            " updated_at=? WHERE id=?",
            (stage, message[:500], now_iso(), meeting_id),
        )


def repair_interrupted() -> int:
    """服務啟動時，把被中斷的會議改為 failed，使用者可按重試（已寫入的逐字稿保留）。"""
    msg = "服務重啟，處理已中斷，請按重試"
    with connect() as c:
        cur = c.execute(
            "UPDATE meetings SET status='failed',"
            " failed_stage=CASE WHEN status='summarizing' OR transcript_complete=1"
            " OR input_type='transcript' THEN 'summarizing' ELSE 'transcribing' END,"
            " error_message=?, updated_at=? WHERE status IN ('queued','transcribing','summarizing')",
            (msg, now_iso()),
        )
        return cur.rowcount


# ---------- transcript ----------

def count_segments(meeting_id: str) -> int:
    with connect() as c:
        return c.execute(
            "SELECT COUNT(*) FROM transcript_segments WHERE meeting_id=?", (meeting_id,)
        ).fetchone()[0]


def _insert_segments(c: sqlite3.Connection, meeting_id: str, segments: Iterable[dict[str, Any]],
                     base_idx: int) -> None:
    c.executemany(
        "INSERT INTO transcript_segments (meeting_id, idx, start_sec, end_sec, speaker, text)"
        " VALUES (?,?,?,?,?,?)",
        [(meeting_id, base_idx + i, s["start"], s["end"], s.get("speaker"), s["text"])
         for i, s in enumerate(segments)],
    )


def set_chunks(meeting_id: str, *, total: int, duration_sec: float | None = None) -> None:
    sets, params = ["chunks_total=?", "updated_at=?"], [total, now_iso()]
    if duration_sec is not None:
        sets.append("duration_sec=?")
        params.append(duration_sec)
    params.append(meeting_id)
    with connect() as c:
        c.execute(f"UPDATE meetings SET {', '.join(sets)} WHERE id=?", params)


def append_segments(meeting_id: str, segments: list[dict[str, Any]], *, chunks_done: int) -> None:
    """一段音訊轉寫完成就立刻寫入（同一個交易內更新進度），結果頁會即時看到。"""
    with connect() as c:
        base = c.execute(
            "SELECT COALESCE(MAX(idx), -1) + 1 FROM transcript_segments WHERE meeting_id=?",
            (meeting_id,)).fetchone()[0]
        _insert_segments(c, meeting_id, segments, base_idx=base)
        c.execute("UPDATE meetings SET chunks_done=?, updated_at=? WHERE id=?",
                  (chunks_done, now_iso(), meeting_id))


def mark_transcript_complete(meeting_id: str, next_status: str) -> None:
    """逐字稿完成：旗標與下一個狀態在同一個交易內改變，畫面不會看到不一致的中間態。"""
    with connect() as c:
        c.execute("UPDATE meetings SET transcript_complete=1, status=?, failed_stage=NULL,"
                  " error_message=NULL, updated_at=? WHERE id=?", (next_status, now_iso(), meeting_id))


def clear_transcript(meeting_id: str) -> None:
    with connect() as c:
        c.execute("DELETE FROM transcript_segments WHERE meeting_id=?", (meeting_id,))
        c.execute("UPDATE meetings SET chunks_done=0, chunks_total=0, transcript_complete=0"
                  " WHERE id=?", (meeting_id,))


def get_segments(meeting_id: str) -> list[dict[str, Any]]:
    with connect() as c:
        rows = c.execute(
            "SELECT idx, start_sec, end_sec, speaker, text FROM transcript_segments"
            " WHERE meeting_id=? ORDER BY idx", (meeting_id,),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------- summary ----------

def clear_summary(meeting_id: str) -> None:
    with connect() as c:
        c.execute("DELETE FROM summaries WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM action_items WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM decisions WHERE meeting_id=?", (meeting_id,))


def save_summary(
    meeting_id: str, overview: str, key_points: list[str],
    action_items: list[dict[str, Any]], decisions: list[dict[str, Any]],
) -> None:
    """同一個交易內寫入 summary、action_items、decisions，並把狀態設為 done。

    source_sec 為 None 代表「來源未確認」，以 -1 存放（欄位為 NOT NULL）。
    """
    def sec(item: dict[str, Any]) -> float:
        return -1.0 if item.get("source_sec") is None else float(item["source_sec"])

    with connect() as c:
        c.execute("DELETE FROM summaries WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM action_items WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM decisions WHERE meeting_id=?", (meeting_id,))
        c.execute(
            "INSERT INTO summaries (meeting_id, overview, key_points) VALUES (?,?,?)",
            (meeting_id, overview, json.dumps(key_points, ensure_ascii=False)),
        )
        c.executemany(
            "INSERT INTO action_items (meeting_id, owner, task, due, source_sec, source_idx)"
            " VALUES (?,?,?,?,?,?)",
            [(meeting_id, a["owner"], a["task"], a["due"], sec(a), a.get("source_idx"))
             for a in action_items],
        )
        c.executemany(
            "INSERT INTO decisions (meeting_id, content, source_sec, source_idx) VALUES (?,?,?,?)",
            [(meeting_id, d["content"], sec(d), d.get("source_idx")) for d in decisions],
        )
        c.execute(
            "UPDATE meetings SET status='done', failed_stage=NULL, error_message=NULL,"
            " updated_at=? WHERE id=?", (now_iso(), meeting_id),
        )


def _src(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    if d["source_sec"] is not None and d["source_sec"] < 0:
        d["source_sec"] = None
    return d


def get_result(meeting_id: str) -> dict[str, Any]:
    """逐字稿、摘要、待辦、決議。"""
    with connect() as c:
        s = c.execute("SELECT overview, key_points FROM summaries WHERE meeting_id=?",
                      (meeting_id,)).fetchone()
        items = c.execute(
            "SELECT id, owner, task, due, is_done, source_sec, source_idx FROM action_items"
            " WHERE meeting_id=? ORDER BY id", (meeting_id,)).fetchall()
        decs = c.execute(
            "SELECT id, content, source_sec, source_idx FROM decisions WHERE meeting_id=? ORDER BY id",
            (meeting_id,)).fetchall()
    summary = None
    if s is not None:
        summary = {"overview": s["overview"], "key_points": json.loads(s["key_points"])}
    return {
        "transcript": get_segments(meeting_id),
        "summary": summary,
        "action_items": [_src(r) | {"is_done": bool(r["is_done"])} for r in items],
        "decisions": [_src(r) for r in decs],
    }


def set_action_done(meeting_id: str, item_id: int, done: bool) -> dict[str, Any] | None:
    with connect() as c:
        cur = c.execute("UPDATE action_items SET is_done=? WHERE id=? AND meeting_id=?",
                        (int(done), item_id, meeting_id))
        if cur.rowcount == 0:
            return None
        row = c.execute(
            "SELECT id, owner, task, due, is_done, source_sec, source_idx FROM action_items WHERE id=?",
            (item_id,)).fetchone()
    return _src(row) | {"is_done": bool(row["is_done"])}
