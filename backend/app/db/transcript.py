"""逐字稿（transcript_segments）與轉寫進度。"""
import sqlite3
from typing import Any, Iterable

from .core import connect, now_iso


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
