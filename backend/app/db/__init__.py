"""資料存取層（S0-A PR 2 由單一 db.py 拆成套件；PR 3 改為命名遷移）。

既有程式一律寫 `from app import db` 再呼叫 `db.xxx()`；本檔重新匯出所有舊名稱，呼叫端不用改。

    core.py        連線、now_iso、PROCESSING、來源欄位轉換 _src、命名遷移執行器
    meetings.py    meetings 資料表
    transcript.py  transcript_segments 與轉寫進度
    summary.py     summaries、action_items、decisions 的整批寫入與讀取
    items.py       待辦單項操作

遷移（見 app/migrations/__init__.py）：
- legacy（user_version 1、2）：SQL 在 app/migrations/legacy_00N_*.py；清單 `MIGRATIONS` 與執行器
  `migrate()` 留在本檔，因為既有測試會直接替換 `db.MIGRATIONS`。
- 命名遷移：`core.apply_named_migrations()`，在 legacy 之後執行。
"""
import importlib
import logging
import sqlite3
from typing import Callable

from .. import config
# 重新匯出（含底線開頭的 _src、_meeting_dict、_insert_segments，維持與舊 db.py 相同的命名空間）
from .core import (PROCESSING, _src, applied_migrations, apply_named_migrations, connect,
                   discover_named_migrations, now_iso)
from .items import set_action_done
from .meetings import (_BOOL_COLS, _meeting_dict, all_audio_paths, count_queued, create_meeting,
                       delete_meeting, fail_meeting, get_meeting, list_meetings, mark_audio_deleted,
                       repair_interrupted, request_summary, set_status, update_meeting_fields)
from .summary import clear_summary, get_result, save_summary, text_items
from .transcript import (_insert_segments, append_segments, clear_transcript, count_segments,
                         get_segments, mark_transcript_complete, set_chunks)

log = logging.getLogger(__name__)

__all__ = [
    "PROCESSING", "MIGRATIONS", "migrate", "init_db", "connect", "now_iso",
    "apply_named_migrations", "discover_named_migrations", "applied_migrations",
    "create_meeting", "get_meeting", "list_meetings", "count_queued", "update_meeting_fields",
    "delete_meeting", "mark_audio_deleted", "all_audio_paths", "set_status", "request_summary",
    "fail_meeting", "repair_interrupted",
    "count_segments", "set_chunks", "append_segments", "mark_transcript_complete",
    "clear_transcript", "get_segments",
    "clear_summary", "save_summary", "get_result", "set_action_done", "text_items",
    # 底線開頭的內部名稱：外部不應使用，列出只為維持與舊 db.py 相同的命名空間
    "_src", "_meeting_dict", "_insert_segments", "_BOOL_COLS",
]

# ---------------------------------------------------------------------------
# legacy 遷移：依序執行，每一步在單一交易內完成，失敗整步回滾；已套用的不會重跑。
# 1 = P0 原始資料表；2 = 逐字稿優先輸出、逐字稿輸入、刪除與音檔保留所需欄位。
# ---------------------------------------------------------------------------

_m1_p0_baseline = importlib.import_module("app.migrations.legacy_001_p0_baseline").up
_m2_transcript_first = importlib.import_module("app.migrations.legacy_002_transcript_first").up

MIGRATIONS: list[Callable[[sqlite3.Connection], None]] = [_m1_p0_baseline, _m2_transcript_first]


def migrate(conn: sqlite3.Connection) -> int:
    """套用尚未執行的 legacy 遷移（conn 必須是 isolation_level=None）。回傳目前 user_version。"""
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
    """建立資料目錄並套用全部遷移：先 legacy（user_version），再命名遷移（schema_migrations）。
    任何一步失敗都會往上拋，服務不啟動。"""
    for d in (config.DATA_DIR, config.audio_dir(), config.tmp_dir()):
        d.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.db_path(), timeout=30, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        migrate(conn)
        apply_named_migrations(conn)
    finally:
        conn.close()
