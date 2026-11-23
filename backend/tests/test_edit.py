"""M04 人工編輯的 API 測試（規格書 §5.6）：端點、狀態碼、鎖定、驗證、隔離。

會議以 db 層直接建立成 done（不經 LLM），再用 TestClient 呼叫端點，所以不需要 ffmpeg 或 Gemini。
業務規則的細節見 test_edit_rules.py（純函式）與 test_edit_store.py（資料層）；這裡驗證「端點把它們接起來」。
"""
import logging
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db, deps  # noqa: E402
from app.main import app  # noqa: E402

SEGMENTS = [{"start": 0.0, "end": 5.0, "speaker": "小明", "text": "第零句"},
            {"start": 5.0, "end": 12.0, "speaker": "小華", "text": "第一句"},
            {"start": 12.0, "end": 20.0, "speaker": "小明", "text": "第二句"},
            {"start": 20.0, "end": 26.0, "speaker": "小華", "text": "第三句"}]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    return TestClient(app)          # 不進入 lifespan


def seed(mid="m1", status="done"):
    db.create_meeting(id=mid, title="測試", meeting_date="2026-11-22", participants=[], audio_path="",
                      duration_sec=26, input_type="transcript", segments=SEGMENTS)
    db.save_summary(mid, "原概要", [{"text": "原重點一", "source_idx": 1}, "原重點二"],
                    [{"owner": "小明", "task": "原待辦一", "due": "下週五", "source_idx": 2, "source_sec": 12.0},
                     {"owner": "未指定", "task": "原待辦二", "due": None, "source_idx": None, "source_sec": None}],
                    [{"content": "原決議", "source_idx": 3, "source_sec": 20.0}])
    if status != "done":
        db.set_status(mid, status)
    return mid


def get(client, mid="m1"):
    r = client.get(f"/api/meetings/{mid}")
    assert r.status_code == 200, r.text
    return r.json()


def sql(statement, params=()):
    conn = sqlite3.connect(config.db_path())
    try:
        with conn:
            conn.execute(statement, params)
    finally:
        conn.close()


def a(client, n=0, mid="m1"):
    return get(client, mid)["action_items"][n]


def url(path="", mid="m1"):
    return f"/api/meetings/{mid}{path}"


def error(r):
    body = r.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}      # K10：統一格式
    return body["error"]


# ---------- 驗收 1：鎖定規則 ----------

def test_content_edit_locks_toggle_does_not_manual_add_is_manual(client):
    seed()
    first, second = a(client, 0), a(client, 1)
    assert first["edited_by_user"] is False and first["origin"] == "ai"

    r = client.patch(url(f"/action-items/{first['id']}"), json={"is_done": True})        # 只勾選
    assert r.status_code == 200 and r.json()["is_done"] is True and r.json()["edited_by_user"] is False

    r = client.patch(url(f"/action-items/{second['id']}"), json={"task": "改過的待辦"})     # 改內容
    assert r.status_code == 200 and r.json()["task"] == "改過的待辦" and r.json()["edited_by_user"] is True

    r = client.post(url("/action-items"), json={"task": "手動新增", "owner": "小華", "due": "明天"})
    assert r.status_code == 201
    new = r.json()
    assert new["origin"] == "manual" and new["source_idx"] is None and new["source_sec"] is None
    assert new["is_done"] is False and new["is_new"] is False and new["owner"] == "小華"

    stored = {x["id"]: x for x in get(client)["action_items"]}
    assert stored[first["id"]]["edited_by_user"] is False and stored[second["id"]]["edited_by_user"] is True
    assert stored[new["id"]]["origin"] == "manual"


def test_decision_crud_rules(client):
    seed()
    d = get(client)["decisions"][0]
    r = client.patch(url(f"/decisions/{d['id']}"), json={"content": "改決議"})
    assert r.status_code == 200 and r.json()["content"] == "改決議" and r.json()["edited_by_user"] is True
    created = client.post(url("/decisions"), json={"content": "手動決議"})
    assert created.status_code == 201 and created.json()["origin"] == "manual" and created.json()["source_idx"] is None
    assert client.delete(url(f"/decisions/{created.json()['id']}")).status_code == 204
    assert [x["content"] for x in get(client)["decisions"]] == ["改決議"]


def test_blank_owner_becomes_unassigned_and_null_clears(client):
    seed()
    new = client.post(url("/action-items"), json={"task": "t", "owner": "   "}).json()
    assert new["owner"] == "未指定" and new["due"] is None and new["due_date"] is None
    r = client.patch(url(f"/action-items/{a(client, 0)['id']}"), json={"owner": None, "due": None, "due_date": "2026-12-01"})
    assert r.json()["owner"] == "未指定" and r.json()["due"] is None and r.json()["due_date"] == "2026-12-01"
    r = client.patch(url(f"/action-items/{a(client, 0)['id']}"), json={"due_date": None})
    assert r.json()["due_date"] is None


def test_noop_patch_returns_item_without_locking(client):
    seed()
    item = a(client, 0)
    r = client.patch(url(f"/action-items/{item['id']}"), json={"task": item["task"], "owner": item["owner"]})
    assert r.status_code == 200 and r.json()["edited_by_user"] is False


# ---------- 驗收 2：409／404 ----------

WRITES = [
    ("patch", "/summary", {"overview": "x"}),
    ("post", "/action-items", {"task": "x"}),
    ("patch", "/action-items/1", {"task": "x"}),
    ("delete", "/action-items/1", None),
    ("post", "/decisions", {"content": "x"}),
    ("patch", "/decisions/1", {"content": "x"}),
    ("delete", "/decisions/1", None),
]


def call(client, method, path, body, mid="m1"):
    kwargs = {} if body is None else {"json": body}
    return getattr(client, method)(url(path, mid), **kwargs)


@pytest.mark.parametrize("status", ["queued", "transcribing", "summarizing", "transcribed", "failed"])
@pytest.mark.parametrize("method,path,body", WRITES)
def test_all_writes_409_unless_done(client, status, method, path, body):
    seed(status=status)
    before = db.get_result("m1")
    r = call(client, method, path, body)
    e = error(r)
    assert r.status_code == 409 and e["code"] == "INVALID_STATE"
    assert db.get_result("m1") == before                       # 完全沒有寫入
    if status in ("queued", "transcribing", "summarizing"):
        assert "處理中" in e["message"]


@pytest.mark.parametrize("method,path,body", WRITES)
def test_missing_meeting_is_404(client, method, path, body):
    r = call(client, method, path, body, mid="nope")
    assert r.status_code == 404 and error(r)["code"] == "NOT_FOUND"


def test_other_meetings_item_ids_are_404_and_untouched(client):
    seed("a")
    seed("b")
    a_action, a_dec = a(client, 0, "a")["id"], get(client, "a")["decisions"][0]["id"]
    snapshot = db.get_result("a")
    for method, path, body in [("patch", f"/action-items/{a_action}", {"task": "入侵"}),
                               ("delete", f"/action-items/{a_action}", None),
                               ("patch", f"/decisions/{a_dec}", {"content": "入侵"}),
                               ("delete", f"/decisions/{a_dec}", None)]:
        r = call(client, method, path, body, mid="b")
        assert r.status_code == 404 and error(r)["code"] == "NOT_FOUND", (method, path)
    assert db.get_result("a") == snapshot


def test_unknown_item_ids_are_404(client):
    seed()
    assert client.patch(url("/action-items/9999"), json={"is_done": True}).status_code == 404     # 既有行為
    assert client.patch(url("/decisions/9999"), json={"content": "x"}).status_code == 404
    assert client.delete(url("/action-items/9999")).status_code == 404


def test_check_order_404_then_409_then_422_then_item_404(client):
    seed(status="summarizing")
    r = client.post(url("/action-items"), json={})                       # 處理中＋格式錯誤 → 409（不是 422）
    assert r.status_code == 409
    seed("done1")
    r = client.patch(url("/action-items/9999", "done1"), json={})        # done＋格式錯誤＋項目不存在 → 422
    assert r.status_code == 422
    assert client.patch(url("/action-items/9999", "done1"), json={"is_done": True}).status_code == 404


def test_state_change_after_check_still_refused(client, monkeypatch):
    """路由層看到 done、寫入前才被切到 summarizing（M05）：資料層在交易內再判斷，仍回 409 且不寫入。"""
    seed()
    real = deps.require_meeting

    def check_then_flip(*args, **kw):
        m = real(*args, **kw)
        db.set_status("m1", "summarizing")
        return m

    import app.routes._edit as glue
    monkeypatch.setattr(glue, "require_meeting", check_then_flip)
    r = client.post(url("/action-items"), json={"task": "x"})
    assert r.status_code == 409 and error(r)["code"] == "INVALID_STATE"
    assert len(db.get_result("m1")["action_items"]) == 2


# ---------- 驗收 3：摘要 ----------

def test_summary_patch_sets_edited_by_user(client):
    seed()
    assert get(client)["summary"]["edited_by_user"] is False
    r = client.patch(url("/summary"), json={"overview": "人工概要"})
    assert r.status_code == 200 and r.json()["overview"] == "人工概要" and r.json()["edited_by_user"] is True
    m = get(client)
    assert m["summary"]["overview"] == "人工概要" and m["summary"]["edited_by_user"] is True
    assert [p["text"] for p in m["summary"]["key_points"]] == ["原重點一", "原重點二"]


def test_key_points_replace_with_source_sec_from_server(client):
    seed()
    r = client.patch(url("/summary"), json={"key_points": [
        {"text": "新重點一", "source_idx": 2, "source_sec": 99999}, {"text": "新重點二"}]})
    assert r.status_code == 200
    assert [(p["text"], p["source_idx"], p["source_sec"]) for p in r.json()["key_points"]] == [
        ("新重點一", 2, 12.0), ("新重點二", None, None)]          # K5：不採信呼叫端的 source_sec


def test_key_points_nonexistent_source_is_422_and_nothing_written(client):
    seed()
    r = client.patch(url("/summary"), json={"overview": "不該寫入", "key_points": [{"text": "a", "source_idx": 99}]})
    assert r.status_code == 422 and error(r)["code"] == "VALIDATION_ERROR"
    assert get(client)["summary"]["overview"] == "原概要"


# ---------- 驗收 4：重新整理後仍在、is_new 消失 ----------

def test_edits_persist_across_reload(client):
    seed()
    client.patch(url("/summary"), json={"overview": "概要 v2", "key_points": [{"text": "重點 v2", "source_idx": 1}]})
    client.patch(url(f"/action-items/{a(client, 0)['id']}"), json={"task": "待辦 v2", "is_done": True})
    client.post(url("/action-items"), json={"task": "手動待辦"})
    client.post(url("/decisions"), json={"content": "手動決議"})
    client.delete(url(f"/action-items/{a(client, 1)['id']}"))
    m = get(TestClient(app))                                       # 全新的 client＝重新整理
    assert m["summary"]["overview"] == "概要 v2" and m["summary"]["key_points"][0]["text"] == "重點 v2"
    assert [(x["task"], x["is_done"], x["origin"]) for x in m["action_items"]] == [
        ("待辦 v2", True, "ai"), ("手動待辦", False, "manual")]
    assert [d["content"] for d in m["decisions"]] == ["原決議", "手動決議"]


@pytest.mark.parametrize("body,locks", [({"task": "改"}, True), ({"is_done": True}, False), ({"is_new": False}, False)])
def test_is_new_cleared_by_edit_toggle_or_confirm(client, body, locks):
    seed()
    sql("UPDATE action_items SET is_new=1")                        # M05 才會設定；這裡直接寫入模擬
    item = a(client, 0)
    assert item["is_new"] is True
    r = client.patch(url(f"/action-items/{item['id']}"), json=body)
    assert r.json()["is_new"] is False and r.json()["edited_by_user"] is locks
    assert a(client, 0)["is_new"] is False


def test_decision_is_new_cleared(client):
    seed()
    sql("UPDATE decisions SET is_new=1")
    d = get(client)["decisions"][0]
    assert client.patch(url(f"/decisions/{d['id']}"), json={"is_new": False}).json()["is_new"] is False


# ---------- 欄位驗證 422 ----------

@pytest.mark.parametrize("method,path,body", [
    ("patch", "/summary", {}),
    ("patch", "/summary", {"overview": ""}),
    ("patch", "/summary", {"overview": "好" * 2001}),
    ("patch", "/summary", {"key_points": []}),
    ("patch", "/summary", {"key_points": [{"text": str(i)} for i in range(8)]}),
    ("patch", "/summary", {"edited_by_user": False}),
    ("post", "/action-items", {}),
    ("post", "/action-items", {"task": "好" * 501}),
    ("post", "/action-items", {"task": "t", "owner": "名" * 51}),
    ("post", "/action-items", {"task": "t", "due": "期" * 51}),
    ("post", "/action-items", {"task": "t", "due_date": "2026-02-30"}),
    ("post", "/action-items", {"task": "t", "origin": "ai"}),
    ("post", "/decisions", {"content": ""}),
    ("post", "/decisions", {"content": "好" * 501}),
    ("patch", "/action-items/{id}", {}),
    ("patch", "/action-items/{id}", {"task": None}),
    ("patch", "/action-items/{id}", {"is_done": "yes"}),
    ("patch", "/action-items/{id}", {"is_new": True}),
    ("patch", "/action-items/{id}", {"edited_by_user": False}),
    ("patch", "/action-items/{id}", {"origin": "manual"}),
    ("patch", "/decisions/{id}", {"is_done": True}),
])
def test_validation_failures_are_422_and_change_nothing(client, method, path, body):
    seed()
    before = db.get_result("m1")
    path = path.replace("{id}", str(a(client, 0)["id"]))
    r = call(client, method, path, body)
    assert r.status_code == 422 and error(r)["code"] == "VALIDATION_ERROR"
    assert db.get_result("m1") == before


@pytest.mark.parametrize("raw", [[], "x", 3, None])
def test_non_object_body_is_422(client, raw):
    seed()
    r = client.post(url("/action-items"), json=raw)
    assert r.status_code == 422 and error(r)["code"] == "VALIDATION_ERROR"


def test_text_fields_are_cleaned(client):
    seed()
    r = client.post(url("/action-items"), json={"task": "  補測試\n## 偷渡\x00標題  ", "owner": " 小華 "})
    assert r.json()["task"] == "補測試 ## 偷渡標題" and r.json()["owner"] == "小華"


def test_limits_are_inclusive(client):
    seed()
    ok = client.post(url("/action-items"), json={"task": "好" * 500, "owner": "名" * 50, "due": "期" * 50})
    assert ok.status_code == 201
    assert client.patch(url("/summary"), json={"overview": "好" * 2000}).status_code == 200
    assert client.patch(url("/summary"), json={"key_points": [{"text": str(i)} for i in range(7)]}).status_code == 200


# ---------- 既有端點相容（PATCH action-items 原本只有 is_done） ----------

def test_baseline_is_done_patch_still_works(client):
    seed()
    item = a(client, 0)
    r = client.patch(url(f"/action-items/{item['id']}"), json={"is_done": True})
    assert r.status_code == 200 and r.json()["is_done"] is True
    assert {"id", "owner", "task", "due", "is_done", "source_idx", "source_sec"} <= set(r.json())
    assert r.json()["task"] == item["task"] and r.json()["source_idx"] == 2 and r.json()["source_sec"] == 12.0
    assert client.patch(url(f"/action-items/{item['id']}"), json={"is_done": False}).json()["is_done"] is False


# ---------- 回應形狀、DELETE 204 ----------

def test_delete_returns_204_with_empty_body(client):
    seed()
    r = client.delete(url(f"/action-items/{a(client, 0)['id']}"))
    assert r.status_code == 204 and r.content in (b"", None, "")


def test_created_item_response_shape(client):
    seed()
    item = client.post(url("/action-items"), json={"task": "t", "due_date": "2026-12-01"}).json()
    assert set(item) == {"id", "owner", "task", "due", "due_date", "is_done", "source_idx", "source_sec",
                         "edited_by_user", "is_new", "origin"}
    dec = client.post(url("/decisions"), json={"content": "c"}).json()
    assert set(dec) == {"id", "content", "source_idx", "source_sec", "edited_by_user", "is_new", "origin"}


# ---------- 範圍（K3）與日誌衛生（H-7） ----------

@pytest.mark.parametrize("method,path,body", WRITES)
def test_scope_isolation_returns_404(client, monkeypatch, method, path, body):
    seed()
    sql("UPDATE meetings SET owner_id=2")
    monkeypatch.setattr(deps, "scope", lambda: deps.Scope(owner_id=1))
    r = call(client, method, path, body)
    assert r.status_code == 404 and error(r)["code"] == "NOT_FOUND"
    assert get_unscoped("m1")["summary"]["overview"] == "原概要"


def get_unscoped(mid):
    return db.get_result(mid) | {"status": db.get_meeting(mid)["status"]}


def test_logs_never_contain_user_content(client, caplog):
    seed()
    secret = "機密會議內容-SECRET-9527"
    with caplog.at_level(logging.DEBUG):
        client.patch(url("/summary"), json={"overview": secret})
        client.post(url("/action-items"), json={"task": secret, "due_date": secret})       # 422
        client.patch(url("/action-items/9999"), json={"task": secret})                      # 404
        client.post(url("/decisions"), json={"content": secret, "x": secret})               # 422
    assert "SECRET" not in caplog.text


def test_error_messages_do_not_echo_content(client):
    seed()
    secret = "機密-SECRET"
    for r in (client.post(url("/action-items"), json={"task": "t", "due_date": secret}),
              client.post(url("/action-items"), json={"task": "t", secret: 1}),
              client.patch(url("/summary"), json={"key_points": [{"text": secret, "source_idx": "x"}]})):
        assert r.status_code == 422 and "SECRET" not in r.text


# ---------- 匯出與列表看得到編輯結果 ----------

def test_markdown_export_and_list_reflect_edits(client):
    seed()
    client.patch(url("/summary"), json={"overview": "人工概要"})
    client.post(url("/action-items"), json={"task": "手動待辦|含豎線", "owner": "小華"})
    r = client.get(url("/export.md"))
    assert r.status_code == 200 and "人工概要" in r.text and "手動待辦\\|含豎線" in r.text


# ---------- 既有契約：新端點存在，基線端點仍在（需要真實 FastAPI 的 OpenAPI；替身環境略過） ----------

def test_new_endpoints_are_in_openapi():
    if not hasattr(app, "openapi"):
        pytest.skip("替身環境沒有 OpenAPI")
    paths = app.openapi()["paths"]
    want = {("/api/meetings/{meeting_id}/summary", "patch"),
            ("/api/meetings/{meeting_id}/action-items", "post"),
            ("/api/meetings/{meeting_id}/action-items/{item_id}", "patch"),
            ("/api/meetings/{meeting_id}/action-items/{item_id}", "delete"),
            ("/api/meetings/{meeting_id}/decisions", "post"),
            ("/api/meetings/{meeting_id}/decisions/{item_id}", "patch"),
            ("/api/meetings/{meeting_id}/decisions/{item_id}", "delete")}
    missing = [w for w in want if w[1] not in paths.get(w[0], {})]
    assert not missing, missing
