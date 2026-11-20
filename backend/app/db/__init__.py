"""資料存取層（S0-A PR 2 由單一 db.py 拆成套件）。

既有程式一律寫 `from app import db` 再呼叫 `db.xxx()`；本檔重新匯出所有舊名稱，呼叫端不用改。

    core.py        連線、now_iso、PROCESSING、來源欄位轉換 _src
    meetings.py    meetings 資料表
    transcript.py  transcript_segments 與轉寫進度
    summary.py     summaries、action_items、decisions 的整批寫入與讀取
    items.py       待辦單項操作

暫時留在本檔：舊的有序遷移（PRAGMA user_version）。既有測試會直接替換 `db.MIGRATIONS`，
所以 `migrate()` 必須讀本模組的 `MIGRATIONS`。S0-A PR 3 改為命名遷移時移出（issues.md S0A-005）。
"""
import logging
import sqlite3
from typing import Callable

from .. import config
# 重新匯出（含底線開頭的 _src、_meeting_dict、_insert_segments，維持與舊 db.py 相同的命名空間）
from .core import PROCESSING, _src, connect, now_iso
from .items import set_action_done
from .meetings import (_BOOL_COLS, _meeting_dict, all_audio_paths, count_queued, create_meeting,
                       delete_meeting, fail_meeting, get_meeting, list_meetings, mark_audio_deleted,
                       repair_interrupted, request_summary, set_status, update_meeting_fields)
from .summary import clear_summary, get_result, save_summary
from .transcript import (_insert_segments, append_segments, clear_transcript, count_segments,
                         get_segments, mark_transcript_complete, set_chunks)

log = logging.getLogger(__name__)

__all__ = [
    "PROCESSING", "MIGRATIONS", "migrate", "init_db", "connect", "now_iso",
    "create_meeting", "get_meeting", "list_meetings", "count_queued", "update_meeting_fields",
    "delete_meeting", "mark_audio_deleted", "all_audio_paths", "set_status", "request_summary",
    "fail_meeting", "repair_interrupted",
    "count_segments", "set_chunks", "append_segments", "mark_transcript_complete",
    "clear_transcript", "get_segments",
    "clear_summary", "save_summary", "get_result", "set_action_done",
    # 底線開頭的內部名稱：外部不應使用，列出只為維持與舊 db.py 相同的命名空間
    "_src", "_meeting_dict", "_insert_segments", "_BOOL_COLS",
]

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


def init_db() -> None:
    for d in (config.DATA_DIR, config.audio_dir(), config.tmp_dir()):
        d.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.db_path(), timeout=30, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        migrate(conn)
    finally:
        conn.close()
