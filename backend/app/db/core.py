"""SQLite 連線（WAL、foreign_keys 開啟）、命名遷移執行器，與各資料表模組共用的小工具。"""
import importlib
import logging
import pkgutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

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


# ---------------------------------------------------------------------------
# 命名遷移（規格書 v1.1 §3.2）：app/migrations/<yyyymmdd>_<模組>.py，以 schema_migrations 記錄。
# 依檔名排序、每個遷移一個獨立交易；失敗整步回滾並往上拋（init_db 失敗＝服務不啟動）。
# legacy_00N_*.py 由 app.db.migrate()（PRAGMA user_version）處理，這裡不碰。
# ---------------------------------------------------------------------------

Migration = tuple[str, Callable[[sqlite3.Connection], None]]


class _MigrationConn:
    """傳給遷移 up() 的連線：只允許逐條 execute／executemany。

    executescript()、commit()、rollback() 會結束執行器開的交易，「每個遷移一個獨立交易、失敗整步回滾」
    就失效了（例：executescript 之後失敗，資料表已建立卻沒有記錄，下次啟動永遠撞到 already exists）。
    """
    _FORBIDDEN = {"executescript", "commit", "rollback", "close"}

    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def __getattr__(self, name: str):
        if name in self._FORBIDDEN:
            raise RuntimeError(f"遷移不可呼叫 conn.{name}()：請逐條使用 conn.execute()，交易由執行器管理")
        return getattr(self._conn, name)


def discover_named_migrations() -> list[Migration]:
    """app/migrations/ 下所有命名遷移（略過 legacy_ 與底線開頭），依檔名排序。"""
    from .. import migrations as pkg

    names = sorted(m.name for m in pkgutil.iter_modules(pkg.__path__)
                   if not m.name.startswith(("_", "legacy_")))
    return [(n, importlib.import_module(f"{pkg.__name__}.{n}").up) for n in names]


def applied_migrations(conn: sqlite3.Connection) -> set[str]:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                 "name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    return {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}


def apply_named_migrations(conn: sqlite3.Connection,
                           migrations: list[Migration] | None = None) -> list[str]:
    """套用尚未記錄的命名遷移（conn 必須是 isolation_level=None）。回傳這次套用的名稱。

    migrations 省略時自動從 app/migrations/ 找；測試可傳入自訂清單。
    """
    items = discover_named_migrations() if migrations is None else migrations
    done = applied_migrations(conn)
    applied = []
    for name, up in items:
        if name in done:
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            up(_MigrationConn(conn))
            if not conn.in_transaction:   # 保險：up() 以其他方式結束了交易
                raise RuntimeError(f"遷移 {name} 結束了執行器的交易（不可 COMMIT），無法保證整步回滾")
            conn.execute("INSERT INTO schema_migrations (name, applied_at) VALUES (?, ?)", (name, now_iso()))
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:       # 交易已不在時再 ROLLBACK 會丟例外、蓋掉原本的錯誤
                conn.execute("ROLLBACK")
            log.error("資料庫遷移 %s 失敗，已回滾，服務不啟動", name)
            raise
        log.info("已套用資料庫遷移 %s", name)
        applied.append(name)
    return applied


def _src(row: sqlite3.Row) -> dict[str, Any]:
    """來源欄位的對外形狀（契約 K5）：資料庫內以 -1 存放的「來源未確認」轉成 None。
    只能在 db 層使用，其他模組不得自行讀寫 source_sec。"""
    d = dict(row)
    if d["source_sec"] is not None and d["source_sec"] < 0:
        d["source_sec"] = None
    return d
