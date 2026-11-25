"""會議（meetings 資料表）：建立、查詢、列表、狀態變更、刪除。"""
import json
import sqlite3
from typing import Any

from .core import connect, now_iso
from .regenerate import INTERRUPTED_MESSAGE
from .transcript import _insert_segments

_BOOL_COLS = ("keep_audio", "want_summary", "has_timestamps", "transcript_complete", "is_demo")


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
    template: str = "general",
) -> None:
    """建立會議。逐字稿輸入時 segments 與會議同一個交易寫入，且逐字稿視為已完整。

    template 須已由呼叫端對照模板登記表驗證（K1）。"""
    now = now_iso()
    with connect() as c:
        c.execute(
            "INSERT INTO meetings (id, title, meeting_date, participants, audio_path, duration_sec,"
            " status, created_at, updated_at, input_type, keep_audio, want_summary, has_timestamps,"
            " transcript_complete, template) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (id, title, meeting_date, json.dumps(participants, ensure_ascii=False), audio_path,
             duration_sec, "queued", now, now, input_type, int(keep_audio), int(want_summary),
             int(has_timestamps), int(segments is not None), template),
        )
        if segments is not None:
            _insert_segments(c, id, segments, base_idx=0)


def get_meeting(meeting_id: str) -> dict[str, Any] | None:
    with connect() as c:
        row = c.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
    return None if row is None else _meeting_dict(row)


def list_meetings(*, limit: int, offset: int, status: str | None,
                  owner_id: int | None = None,
                  extra: list[tuple[str, list]] = ()) -> tuple[list[dict[str, Any]], int]:
    """owner_id 為 None＝不限範圍（契約 K3：路由一律傳入 deps.scope().owner_id）。

    extra：hooks.register_meeting_filter 產生的 (SQL 片段, 參數)。片段來自模組程式碼、以 m 指稱
    meetings 表；使用者輸入只會出現在參數中。"""
    conds, params = [], []
    if status:
        conds.append("m.status = ?")
        params.append(status)
    if owner_id is not None:
        conds.append("m.owner_id = ?")
        params.append(owner_id)
    for fragment, fragment_params in extra:
        conds.append(f"({fragment})")
        params.extend(fragment_params)
    where = f"WHERE {' AND '.join(conds)}" if conds else ""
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
    participants: list[str] | None = None, template: str | None = None,
) -> None:
    sets, params = ["updated_at=?"], [now_iso()]
    if template is not None:
        sets.append("template=?")
        params.append(template)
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
    """服務啟動時修復被中斷的背景任務，回傳修復的會議數（R-1，規格書 §5.7）。

    1. **重新生成被中斷**（summarizing 且已有摘要列，K7）：改回 done，error_message 說明原因，
       既有內容（含人工修改）完全不動，**不得**設為 failed——failed 的「重試」曾經會清掉人工內容。
    2. 其餘（排隊、轉寫中、第一次摘要中）：改為 failed，使用者可按重試（已寫入的逐字稿保留）。
    兩步在同一個交易內，所以不會有一半修好的狀態。
    """
    msg = "服務重啟，處理已中斷，請按重試"
    now = now_iso()
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        restored = c.execute(
            "UPDATE meetings SET status='done', failed_stage=NULL, error_message=?, updated_at=?"
            " WHERE status='summarizing' AND EXISTS (SELECT 1 FROM summaries s WHERE s.meeting_id = meetings.id)",
            (INTERRUPTED_MESSAGE, now),
        ).rowcount
        failed = c.execute(
            "UPDATE meetings SET status='failed',"
            " failed_stage=CASE WHEN status='summarizing' OR transcript_complete=1"
            " OR input_type='transcript' THEN 'summarizing' ELSE 'transcribing' END,"
            " error_message=?, updated_at=? WHERE status IN ('queued','transcribing','summarizing')",
            (msg, now),
        ).rowcount
        return restored + failed
