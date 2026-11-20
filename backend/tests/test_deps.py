"""S0-A PR 2：deps.require_meeting()、deps.scope() 與 db 套件拆分的個別功能檢測。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db, deps  # noqa: E402
from app.errors import AppError  # noqa: E402

SEG = [{"start": 0.0, "end": 1.0, "text": "你好"}]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()


def _meeting(mid="m1", status="done"):
    db.create_meeting(id=mid, title="測試", meeting_date="2026-11-20", participants=[], audio_path="",
                      duration_sec=1.0, input_type="transcript", segments=SEG)
    db.set_status(mid, status)
    return mid


# ---------- require_meeting ----------

def test_missing_meeting_is_404(env):
    with pytest.raises(AppError) as e:
        deps.require_meeting("nope")
    assert (e.value.status, e.value.code, e.value.message) == (404, "NOT_FOUND", "找不到這場會議")


@pytest.mark.parametrize("status", db.PROCESSING)
def test_idle_rejects_processing_with_action_in_message(env, status):
    mid = _meeting(status=status)
    with pytest.raises(AppError) as e:
        deps.require_meeting(mid, idle=True, action="修改")
    assert (e.value.status, e.value.code, e.value.message) == (409, "INVALID_STATE", "會議處理中，無法修改")


@pytest.mark.parametrize("status", db.PROCESSING)
def test_not_idle_returns_processing_meeting(env, status):
    assert deps.require_meeting(_meeting(status=status))["status"] == status


@pytest.mark.parametrize("status", ["done", "failed", "transcribed"])
def test_idle_allows_finished_states(env, status):
    assert deps.require_meeting(_meeting(status=status), idle=True)["id"] == "m1"


def test_restricted_scope_hides_meetings_of_other_owners(env, monkeypatch):
    """M17 啟用後的行為：不屬於目前擁有者的會議一律 404（不透露是否存在）。"""
    mid = _meeting()
    monkeypatch.setattr(deps, "scope", lambda: deps.Scope(owner_id=1))
    with pytest.raises(AppError) as e:
        deps.require_meeting(mid)
    assert e.value.status == 404


def test_scope_is_unrestricted_until_login_exists():
    assert deps.scope() == deps.Scope() and deps.scope().unrestricted and deps.scope().owner_id is None


def test_api_messages_unchanged_after_switch_to_deps(env):
    """改用 require_meeting 後，API 回應碼與訊息與 v0.3 相同。"""
    from fastapi.testclient import TestClient

    from app.main import app
    client = TestClient(app)
    _meeting("busy", status="summarizing")
    for method, url, action in [("patch", "/api/meetings/busy", "修改"),
                                ("delete", "/api/meetings/busy", "刪除"),
                                ("delete", "/api/meetings/busy/audio", "刪除音檔")]:
        kwargs = {"json": {"title": "x"}} if method == "patch" else {}
        r = getattr(client, method)(url, **kwargs)
        assert r.status_code == 409
        assert r.json() == {"error": {"code": "INVALID_STATE", "message": f"會議處理中，無法{action}"}}
    r = client.get("/api/meetings/nope")
    assert r.status_code == 404 and r.json()["error"] == {"code": "NOT_FOUND", "message": "找不到這場會議"}


# ---------- db 套件 ----------

# 舊 db.py（v0.3）頂層的所有名稱；拆成套件後必須仍可用 db.<名稱> 取得
OLD_DB_NAMES = [
    "PROCESSING", "MIGRATIONS", "migrate", "now_iso", "connect", "init_db", "_m1_p0_baseline",
    "_m2_transcript_first", "_BOOL_COLS", "_meeting_dict", "create_meeting", "get_meeting",
    "list_meetings", "count_queued", "update_meeting_fields", "delete_meeting", "mark_audio_deleted",
    "all_audio_paths", "set_status", "request_summary", "fail_meeting", "repair_interrupted",
    "count_segments", "_insert_segments", "set_chunks", "append_segments", "mark_transcript_complete",
    "clear_transcript", "get_segments", "clear_summary", "save_summary", "_src", "get_result",
    "set_action_done", "log",
]


@pytest.mark.parametrize("name", OLD_DB_NAMES)
def test_old_db_names_still_available(name):
    assert hasattr(db, name)


def test_list_meetings_scope_none_returns_all(env):
    _meeting("a")
    _meeting("b")
    items, total = db.list_meetings(limit=10, offset=0, status=None, owner_id=None)
    assert total == 2 and {m["id"] for m in items} == {"a", "b"}


def test_list_endpoint_uses_patched_scope(env, monkeypatch):
    """S0A-008：列表端點以 deps.scope() 呼叫，所以替換 deps.scope（M17 的做法、或測試的 monkeypatch）會立即生效。"""
    import sqlite3

    from fastapi.testclient import TestClient

    from app.main import app
    _meeting("mine")
    _meeting("other")
    conn = sqlite3.connect(config.db_path())
    with conn:
        conn.execute("UPDATE meetings SET owner_id=1 WHERE id='mine'")
        conn.execute("UPDATE meetings SET owner_id=2 WHERE id='other'")
    conn.close()
    monkeypatch.setattr(deps, "scope", lambda: deps.Scope(owner_id=1))
    ids = [m["id"] for m in TestClient(app).get("/api/meetings").json()["items"]]
    assert ids == ["mine"]
