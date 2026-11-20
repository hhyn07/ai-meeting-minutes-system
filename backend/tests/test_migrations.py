"""S0-A PR 3：命名遷移與 K1 共用欄位（規格書 v1.1 §3.2、§3.4 K1、§5.1 驗收 3；§10.2 test_contract_migrations）。"""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db, deps  # noqa: E402
from app.db import core  # noqa: E402
from app.errors import AppError  # noqa: E402

S0 = "20261116_000_s0_shared_columns"

# K1：表 → {欄位: (型別, NOT NULL, 預設值)}
K1 = {
    "meetings": {"template": ("TEXT", 1, "'general'"), "is_demo": ("INTEGER", 1, "0"),
                 "transcript_edited_at": ("TEXT", 0, None), "owner_id": ("INTEGER", 0, None),
                 "series_id": ("INTEGER", 0, None)},
    "transcript_segments": {"edited": ("INTEGER", 1, "0"), "original_text": ("TEXT", 0, None)},
    "summaries": {"open_questions": ("TEXT", 1, "'[]'"), "edited_by_user": ("INTEGER", 1, "0"),
                  "generated_at": ("TEXT", 0, None)},
    "action_items": {"edited_by_user": ("INTEGER", 1, "0"), "is_new": ("INTEGER", 1, "0"),
                     "origin": ("TEXT", 1, "'ai'"), "due_date": ("TEXT", 0, None)},
    "decisions": {"edited_by_user": ("INTEGER", 1, "0"), "is_new": ("INTEGER", 1, "0"),
                  "origin": ("TEXT", 1, "'ai'")},
}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    return tmp_path


def _conn():
    return sqlite3.connect(config.db_path(), isolation_level=None)


def _columns(conn, table):
    return {r[1]: (r[2], r[3], r[4]) for r in conn.execute(f"PRAGMA table_info({table})")}


def _v03_db_with_data():
    """建立 v0.3 的資料庫（user_version＝2、沒有 schema_migrations）並放入資料。"""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = _conn()
    db.migrate(conn)
    conn.execute("INSERT INTO meetings (id,title,meeting_date,audio_path,status,created_at,updated_at,"
                 "transcript_complete) VALUES ('old','舊會議','2026-01-01','','done','t','t',1)")
    conn.execute("INSERT INTO transcript_segments (meeting_id,idx,start_sec,end_sec,text) VALUES ('old',0,0,1,'舊')")
    conn.execute("INSERT INTO summaries (meeting_id,overview,key_points) VALUES ('old','概要','[\"a\"]')")
    conn.execute("INSERT INTO action_items (meeting_id,task,source_sec,source_idx) VALUES ('old','舊待辦',0,0)")
    conn.execute("INSERT INTO decisions (meeting_id,content,source_sec,source_idx) VALUES ('old','舊決議',0,0)")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    conn.close()


# ---------- K1 欄位 ----------

def test_fresh_database_has_all_k1_columns(env):
    db.init_db()
    conn = _conn()
    for table, cols in K1.items():
        actual = _columns(conn, table)
        for name, spec in cols.items():
            assert actual.get(name) == spec, f"{table}.{name}"
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert db.applied_migrations(conn) == {S0}
    conn.close()


def test_contract_migrations_upgrade_v03_keeps_data_and_fills_defaults(env):
    """§5.1 驗收 3：從 v0.3（user_version=2）升級，資料保留、schema_migrations 建立、共用欄位帶預設值。"""
    _v03_db_with_data()
    db.init_db()
    m = db.get_meeting("old")
    assert m["title"] == "舊會議" and m["template"] == "general" and m["is_demo"] == 0 and m["owner_id"] is None
    r = db.get_result("old")
    assert r["summary"]["overview"] == "概要" and r["action_items"][0]["task"] == "舊待辦"
    conn = _conn()
    row = conn.execute("SELECT open_questions, edited_by_user, generated_at FROM summaries").fetchone()
    assert row == ("[]", 0, None)
    assert conn.execute("SELECT edited_by_user, is_new, origin, due_date FROM action_items").fetchone() == (0, 0, "ai", None)
    assert conn.execute("SELECT edited_by_user, is_new, origin FROM decisions").fetchone() == (0, 0, "ai")
    assert conn.execute("SELECT edited, original_text FROM transcript_segments").fetchone() == (0, None)
    conn.close()


def test_contract_migrations_rerun_does_not_reapply(env):
    db.init_db()
    db.init_db()       # 重複啟動：ALTER TABLE 若重跑會因欄位已存在而失敗
    conn = _conn()
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE name=?", (S0,)).fetchone()[0] == 1
    conn.close()


# ---------- 執行器 ----------

def _bad(c):
    c.execute("ALTER TABLE meetings ADD COLUMN should_not_exist TEXT")
    raise RuntimeError("boom")


def _good(c):
    c.execute("CREATE TABLE good_table (id INTEGER)")


def test_failed_named_migration_rolls_back_and_is_not_recorded(env):
    db.init_db()
    conn = _conn()
    with pytest.raises(RuntimeError):
        db.apply_named_migrations(conn, [("20990101_good", _good), ("20990102_bad", _bad)])
    assert "should_not_exist" not in _columns(conn, "meetings")
    names = db.applied_migrations(conn)
    # 每個遷移獨立交易：前一個成功的保留，失敗的不記錄
    assert "20990101_good" in names and "20990102_bad" not in names
    assert conn.execute("SELECT name FROM sqlite_master WHERE name='good_table'").fetchone()
    conn.close()


def test_failed_named_migration_aborts_startup(env, monkeypatch):
    """init_db 失敗＝服務不啟動（lifespan 會拋出例外）。"""
    monkeypatch.setattr(core, "discover_named_migrations", lambda: [("20990102_bad", _bad)])
    with pytest.raises(RuntimeError):
        db.init_db()


def test_runner_applies_in_list_order_and_records_each(env):
    """執行器照清單順序執行（排序由 discover_named_migrations 負責，見下一個測試），每個都記錄。"""
    db.init_db()
    order = []
    conn = _conn()
    applied = db.apply_named_migrations(conn, [("20990101_a", lambda c: order.append("a")),
                                               ("20990103_c", lambda c: order.append("c"))])
    assert order == ["a", "c"] and applied == ["20990101_a", "20990103_c"]
    assert db.apply_named_migrations(conn, [("20990101_a", lambda c: order.append("again"))]) == []
    assert order == ["a", "c"]
    conn.close()


def test_discovery_sorted_s0_first_and_skips_legacy():
    names = [n for n, _ in db.discover_named_migrations()]
    assert names == sorted(names)
    assert names[0] == S0, "S0 共用欄位遷移必須永遠第一個執行"
    assert all(n >= "20261116" for n in names), "命名遷移的日期不得早於 20261116"
    assert not any(n.startswith("legacy_") for n in names)


def test_legacy_migrations_still_patchable_via_db_MIGRATIONS():
    """既有測試以 monkeypatch 替換 db.MIGRATIONS；PR 3 之後仍必須有效（S0A-005）。"""
    from app.migrations import legacy_001_p0_baseline, legacy_002_transcript_first
    assert db.MIGRATIONS == [legacy_001_p0_baseline.up, legacy_002_transcript_first.up]


# ---------- S0A-007：owner_id 篩選（欄位現在存在了） ----------

def _seed_owned(env):
    db.init_db()
    for mid, owner in (("a", 1), ("b", 2), ("c", None)):
        db.create_meeting(id=mid, title=mid, meeting_date="2026-11-20", participants=[], audio_path="",
                          duration_sec=1.0, input_type="transcript",
                          segments=[{"start": 0, "end": 1, "text": "x"}])
        with db.connect() as c:
            c.execute("UPDATE meetings SET owner_id=? WHERE id=?", (owner, mid))


def test_list_meetings_filters_by_owner(env):
    _seed_owned(env)
    items, total = db.list_meetings(limit=10, offset=0, status=None, owner_id=1)
    assert total == 1 and [m["id"] for m in items] == ["a"]
    _, total_all = db.list_meetings(limit=10, offset=0, status=None, owner_id=None)
    assert total_all == 3


def test_require_meeting_with_matching_owner(env, monkeypatch):
    _seed_owned(env)
    monkeypatch.setattr(deps, "scope", lambda: deps.Scope(owner_id=1))
    assert deps.require_meeting("a")["id"] == "a"
    for other in ("b", "c"):            # 別人的、沒有擁有者的都看不到
        with pytest.raises(AppError) as e:
            deps.require_meeting(other)
        assert e.value.status == 404
