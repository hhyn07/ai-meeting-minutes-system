"""SQLite 連線與資料存取（WAL、foreign_keys 開啟）。"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterable, Iterator

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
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
);
CREATE TABLE IF NOT EXISTS transcript_segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    start_sec REAL NOT NULL,
    end_sec REAL NOT NULL,
    speaker TEXT,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_segments_meeting ON transcript_segments(meeting_id, idx);
CREATE TABLE IF NOT EXISTS summaries (
    meeting_id TEXT PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
    overview TEXT NOT NULL,
    key_points TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS action_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    owner TEXT NOT NULL DEFAULT '未指定',
    task TEXT NOT NULL,
    due TEXT,
    is_done INTEGER NOT NULL DEFAULT 0,
    source_sec REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    source_sec REAL NOT NULL DEFAULT 0
);
"""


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
    for d in (config.DATA_DIR, config.audio_dir(), config.tmp_dir(), config.models_dir()):
        d.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.db_path(), timeout=30)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


# ---------- meetings ----------

def create_meeting(
    *, id: str, title: str, meeting_date: str, participants: list[str],
    audio_path: str, duration_sec: float | None,
) -> None:
    now = now_iso()
    with connect() as c:
        c.execute(
            "INSERT INTO meetings (id, title, meeting_date, participants, audio_path,"
            " duration_sec, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (id, title, meeting_date, json.dumps(participants, ensure_ascii=False),
             audio_path, duration_sec, "queued", now, now),
        )


def get_meeting(meeting_id: str) -> dict[str, Any] | None:
    with connect() as c:
        row = c.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["participants"] = json.loads(d["participants"] or "[]")
    return d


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


def fail_meeting(meeting_id: str, stage: str, message: str) -> None:
    with connect() as c:
        c.execute(
            "UPDATE meetings SET status='failed', failed_stage=?, error_message=?,"
            " updated_at=? WHERE id=?",
            (stage, message, now_iso(), meeting_id),
        )


def repair_interrupted() -> int:
    """服務啟動時，把被中斷的會議改為 failed，使用者可按重試。"""
    now = now_iso()
    msg = "服務重啟，處理已中斷，請按重試"
    with connect() as c:
        cur = c.execute(
            "UPDATE meetings SET status='failed',"
            " failed_stage=CASE status WHEN 'summarizing' THEN 'summarizing' ELSE 'transcribing' END,"
            " error_message=?, updated_at=? WHERE status IN ('queued','transcribing','summarizing')",
            (msg, now),
        )
        return cur.rowcount


# ---------- transcript ----------

def count_segments(meeting_id: str) -> int:
    with connect() as c:
        return c.execute(
            "SELECT COUNT(*) FROM transcript_segments WHERE meeting_id=?", (meeting_id,)
        ).fetchone()[0]


def replace_segments(meeting_id: str, segments: Iterable[dict[str, Any]]) -> None:
    """同一個交易內寫入逐字稿（先清舊資料）。"""
    with connect() as c:
        c.execute("DELETE FROM transcript_segments WHERE meeting_id=?", (meeting_id,))
        c.executemany(
            "INSERT INTO transcript_segments (meeting_id, idx, start_sec, end_sec, speaker, text)"
            " VALUES (?,?,?,?,NULL,?)",
            [(meeting_id, i, s["start"], s["end"], s["text"]) for i, s in enumerate(segments)],
        )


def clear_transcript(meeting_id: str) -> None:
    with connect() as c:
        c.execute("DELETE FROM transcript_segments WHERE meeting_id=?", (meeting_id,))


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
    """同一個交易內寫入 summary、action_items、decisions，並把狀態設為 done。"""
    with connect() as c:
        c.execute("DELETE FROM summaries WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM action_items WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM decisions WHERE meeting_id=?", (meeting_id,))
        c.execute(
            "INSERT INTO summaries (meeting_id, overview, key_points) VALUES (?,?,?)",
            (meeting_id, overview, json.dumps(key_points, ensure_ascii=False)),
        )
        c.executemany(
            "INSERT INTO action_items (meeting_id, owner, task, due, source_sec) VALUES (?,?,?,?,?)",
            [(meeting_id, a["owner"], a["task"], a["due"], a["source_sec"]) for a in action_items],
        )
        c.executemany(
            "INSERT INTO decisions (meeting_id, content, source_sec) VALUES (?,?,?)",
            [(meeting_id, d["content"], d["source_sec"]) for d in decisions],
        )
        c.execute(
            "UPDATE meetings SET status='done', failed_stage=NULL, error_message=NULL,"
            " updated_at=? WHERE id=?", (now_iso(), meeting_id),
        )


def get_result(meeting_id: str) -> dict[str, Any]:
    """done 時的完整結果。"""
    with connect() as c:
        s = c.execute("SELECT overview, key_points FROM summaries WHERE meeting_id=?",
                      (meeting_id,)).fetchone()
        items = c.execute(
            "SELECT owner, task, due, source_sec FROM action_items WHERE meeting_id=? ORDER BY id",
            (meeting_id,)).fetchall()
        decs = c.execute(
            "SELECT content, source_sec FROM decisions WHERE meeting_id=? ORDER BY id",
            (meeting_id,)).fetchall()
    summary = None
    if s is not None:
        summary = {"overview": s["overview"], "key_points": json.loads(s["key_points"])}
    return {
        "transcript": get_segments(meeting_id),
        "summary": summary,
        "action_items": [dict(r) for r in items],
        "decisions": [dict(r) for r in decs],
    }
