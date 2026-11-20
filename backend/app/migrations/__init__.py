"""資料庫遷移（S0-A PR 3，規格書 v1.1 §3.2）。

兩種遷移：

1. legacy_00N_*.py：v0.3 以前的有序遷移，以 PRAGMA user_version 記錄（1、2）。
   清單是 app.db.MIGRATIONS，由 app.db.migrate() 執行。新程式不要再新增 legacy 遷移。
2. 命名遷移 <yyyymmdd>_<模組>.py：以 schema_migrations 資料表記錄，由
   app.db.core.apply_named_migrations() 依「檔名排序」執行，每個遷移一個獨立交易，
   失敗整步回滾並中止啟動。

每個遷移檔提供 `up(conn: sqlite3.Connection) -> None`。

規則（§3.2）：
- 模組遷移只能建立「自己的」資料表、欄位、索引、觸發器，不得更動其他模組的資料表。
- 共用欄位（K1）只在 20261116_000_s0_shared_columns 建立；它必須永遠排在第一個
  （tests/test_migrations.py 會檢查）。新遷移的日期請用實際建立當天，不得早於 20261116。
- 已合併的遷移不可再修改內容；要改請新增一個遷移。
- up(conn) 只能逐條呼叫 conn.execute()／executemany()；不可使用 executescript()、commit()、rollback()
  （會結束執行器的交易，失敗時無法整步回滾；執行器會直接拒絕）。
"""
