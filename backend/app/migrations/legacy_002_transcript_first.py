"""legacy 遷移 2（user_version 2）：逐字稿優先輸出、逐字稿輸入、刪除與音檔保留所需欄位。
內容自 v0.3 db.py 原樣搬移，不可修改。"""
import sqlite3

LEGACY_VERSION = 2


def up(c: sqlite3.Connection) -> None:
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
