"""S0 共用欄位（契約 K1，規格書 v1.1 §3.4）。兩人都會讀寫的欄位一次建好，之後各模組不再改共用表。

| 表 | 欄位 | 寫入者 |
|---|---|---|
| meetings | template、is_demo、transcript_edited_at、owner_id、series_id | 基線／M06／M08／M17／M16 |
| transcript_segments | edited、original_text | M08 |
| summaries | open_questions、edited_by_user、generated_at | M02、M05／M04／基線、M05 |
| action_items | edited_by_user、is_new、origin、due_date | M04／M05／M04／M13a、M04 |
| decisions | edited_by_user、is_new、origin | M04／M05／M04 |

已合併後不可修改；要改走契約變更流程（§8.3）並新增遷移。
"""
import sqlite3

STATEMENTS = (
    # meetings
    "ALTER TABLE meetings ADD COLUMN template TEXT NOT NULL DEFAULT 'general'",
    "ALTER TABLE meetings ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE meetings ADD COLUMN transcript_edited_at TEXT",
    "ALTER TABLE meetings ADD COLUMN owner_id INTEGER",
    "ALTER TABLE meetings ADD COLUMN series_id INTEGER",
    # transcript_segments
    "ALTER TABLE transcript_segments ADD COLUMN edited INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE transcript_segments ADD COLUMN original_text TEXT",
    # summaries（open_questions 為 JSON 物件陣列，形狀見 K6）
    "ALTER TABLE summaries ADD COLUMN open_questions TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE summaries ADD COLUMN edited_by_user INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE summaries ADD COLUMN generated_at TEXT",
    # action_items
    "ALTER TABLE action_items ADD COLUMN edited_by_user INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE action_items ADD COLUMN is_new INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE action_items ADD COLUMN origin TEXT NOT NULL DEFAULT 'ai'",
    "ALTER TABLE action_items ADD COLUMN due_date TEXT",
    # decisions
    "ALTER TABLE decisions ADD COLUMN edited_by_user INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE decisions ADD COLUMN is_new INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE decisions ADD COLUMN origin TEXT NOT NULL DEFAULT 'ai'",
    # 跨會議查詢會依擁有者（K3 scope）與系列（M16）篩選
    "CREATE INDEX IF NOT EXISTS idx_meetings_owner ON meetings(owner_id)",
    "CREATE INDEX IF NOT EXISTS idx_meetings_series ON meetings(series_id)",
)


def up(c: sqlite3.Connection) -> None:
    for stmt in STATEMENTS:
        c.execute(stmt)
