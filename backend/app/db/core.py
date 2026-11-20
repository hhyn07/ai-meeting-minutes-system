"""SQLite 連線（WAL、foreign_keys 開啟）與各資料表模組共用的小工具。"""
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .. import config

log = logging.getLogger("app.db")

PROCESSING = ("queued", "transcribing", "summarizing")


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


def _src(row: sqlite3.Row) -> dict[str, Any]:
    """來源欄位的對外形狀（契約 K5）：資料庫內以 -1 存放的「來源未確認」轉成 None。
    只能在 db 層使用，其他模組不得自行讀寫 source_sec。"""
    d = dict(row)
    if d["source_sec"] is not None and d["source_sec"] < 0:
        d["source_sec"] = None
    return d
