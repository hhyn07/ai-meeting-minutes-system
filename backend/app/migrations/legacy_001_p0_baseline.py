"""legacy 遷移 1（user_version 1）：P0 原始資料表。內容自 v0.3 db.py 原樣搬移，不可修改。"""
import sqlite3

LEGACY_VERSION = 1


def up(c: sqlite3.Connection) -> None:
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
