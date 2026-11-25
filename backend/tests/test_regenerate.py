"""M05 重新生成與合併的測試（規格書 §5.7 驗收 1 到 6）。

分層（讓每一層都能單獨驗證，也能在缺少某些依賴時只跳過需要它的測試）：
  A. 資料層與服務層（db/regenerate.py、services/regenerate.py）：只用 SQLite 與標準函式庫。
     摘要以假的函式取代（不經 LLM），會議以 db 層直接建立成 done。
  B. 管線（R-1 的 prepare_retry、run_meeting）：需要 pydantic（pipeline 會匯入 LLM 層）。
  C. API（POST /regenerate、GET 的既有結果與 summary_stale）：需要 fastapi＋httpx，用 TestClient。
合併規則本身的細節在 test_merge.py（純函式）；鎖定語意的契約在 test_contract_locks.py。
"""
import json
import logging
import sqlite3
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db  # noqa: E402
from app.db import regenerate as store  # noqa: E402
from app.services import gemini, regenerate  # noqa: E402

SEGMENTS = [{"start": 0.0, "end": 5.0, "speaker": "小明", "text": "第零句"},
            {"start": 5.0, "end": 12.0, "speaker": "小華", "text": "第一句"},
            {"start": 12.0, "end": 20.0, "speaker": "小明", "text": "第二句"},
            {"start": 20.0, "end": 26.0, "speaker": "小華", "text": "第三句"}]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "FAKE_LLM", False)
    db.init_db()
    return tmp_path


def sql(statement, params=()):
    conn = sqlite3.connect(config.db_path())
    try:
        with conn:
            conn.execute(statement, params)
    finally:
        conn.close()


def rows(statement, params=()):
    conn = sqlite3.connect(config.db_path())
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(statement, params)]
    finally:
        conn.close()


def seed(mid="m1", *, has_timestamps=True):
    """done 的會議：3 條待辦（A1 有來源 2、A2 來源未確認、A3 有來源 3）與 2 條決議。"""
    db.create_meeting(id=mid, title="測試", meeting_date="2026-11-24", participants=[], audio_path="",
                      duration_sec=26, input_type="transcript", segments=SEGMENTS, has_timestamps=has_timestamps)
    db.save_summary(
        mid, "原概要", [{"text": "原重點一", "source_idx": 1}, "原重點二"],
        [{"owner": "小明", "task": "補齊測試資料", "due": "下週五", "source_idx": 2, "source_sec": 12.0},
         {"owner": "未指定", "task": "確認部署方式", "due": None, "source_idx": None, "source_sec": None},
         {"owner": "小華", "task": "整理會議紀錄並寄出", "due": None, "source_idx": 3, "source_sec": 20.0}],
        [{"content": "簡報統一使用學校的範本", "source_idx": 3, "source_sec": 20.0},
         {"content": "每週三固定開會", "source_idx": 0, "source_sec": 0.0}],
        open_questions=[{"text": "舊的待確認事項", "source_idx": 1}])
    return mid


def action(mid, task):
    return next(a for a in db.get_result(mid)["action_items"] if a["task"] == task)


def by_id(mid, item_id):
    return next(a for a in db.get_result(mid)["action_items"] if a["id"] == item_id)


def llm_result(*, overview="新概要", key_points=None, open_questions=None, actions=(), decisions=()):
    """假的摘要結果：回傳 (out, actions, decisions)，形狀與 postprocess.summarize 相同。"""
    out = SimpleNamespace(
        overview=overview,
        key_points=key_points if key_points is not None else [SimpleNamespace(text="新重點", source_idx=1)],
        open_questions=open_questions if open_questions is not None else [SimpleNamespace(text="新的待確認事項", source_idx=2)])
    acts = [{"owner": "未指定", "due": None, "source_idx": None, "source_sec": None, **a} for a in actions]
    return lambda meeting, segments: (out, acts, [dict(d) for d in decisions])


def a_new(task, idx=None, **kw):
    return {"task": task, "source_idx": idx, **kw}


def snapshot(mid):
    """資料的完整快照（用來證明失敗時「完全不變」）。不含 updated_at；generated_at 另外取。"""
    m = db.get_meeting(mid)
    return {"result": db.get_result(mid), "generated_at": store.get_generated_at(mid),
            "status": m["status"], "error_message": m["error_message"]}


def start(mid, rewrite=False, fn=None):
    store.begin_regeneration(mid)
    return regenerate.run_regeneration(mid, rewrite, summarize=fn)


# ======================================================================
# A. 驗收 1、2、3：人工內容保留、重複不出現第二份、新項目 is_new
# ======================================================================

def test_edited_manual_and_done_items_survive_with_content_and_done_unchanged(env):
    """驗收 1：手改一條待辦、新增一條待辦、勾選一條完成後重新生成：三條都在，內容與勾選不變。"""
    mid = seed()
    a1, a2 = action(mid, "補齊測試資料"), action(mid, "確認部署方式")
    sql("UPDATE action_items SET task='補齊測試資料（人工改過）', edited_by_user=1 WHERE id=?", (a1["id"],))
    sql("UPDATE action_items SET is_done=1 WHERE id=?", (a2["id"],))
    sql("INSERT INTO action_items (meeting_id, owner, task, due, source_sec, source_idx, origin)"
        " VALUES (?, '小華', '手動新增的待辦', NULL, -1, NULL, 'manual')", (mid,))
    manual_id = rows("SELECT id FROM action_items WHERE origin='manual'")[0]["id"]

    # 新結果：完全沒有提到這三條（模擬 LLM 這次沒有產出它們）
    assert start(mid, fn=llm_result(actions=[a_new("全新的另一件事情", 0)])) is True

    items = {a["id"]: a for a in db.get_result(mid)["action_items"]}
    assert items[a1["id"]]["task"] == "補齊測試資料（人工改過）" and items[a1["id"]]["edited_by_user"] is True
    assert items[manual_id]["task"] == "手動新增的待辦" and items[manual_id]["origin"] == "manual"
    assert items[a2["id"]]["is_done"] is True and items[a2["id"]]["task"] == "確認部署方式"
    assert db.get_meeting(mid)["status"] == "done"


def test_new_item_duplicating_a_locked_item_does_not_appear_twice(env):
    """驗收 2。"""
    mid = seed()
    a1 = action(mid, "補齊測試資料")
    sql("UPDATE action_items SET task='補齊測試資料（人工改過）', edited_by_user=1 WHERE id=?", (a1["id"],))
    start(mid, fn=llm_result(actions=[a_new("補齊測試資料", 2)]))
    tasks = [a["task"] for a in db.get_result(mid)["action_items"] if "補齊測試資料" in a["task"]]
    assert tasks == ["補齊測試資料（人工改過）"]


def test_decision_duplicating_a_locked_decision_does_not_appear_twice(env):
    mid = seed()
    d = db.get_result(mid)["decisions"][0]
    sql("UPDATE decisions SET content='簡報統一使用學校的範本（改過）', edited_by_user=1 WHERE id=?", (d["id"],))
    start(mid, fn=llm_result(decisions=[{"content": "簡報統一使用學校的範本", "source_idx": 3}]))
    contents = [x["content"] for x in db.get_result(mid)["decisions"] if "學校的範本" in x["content"]]
    assert contents == ["簡報統一使用學校的範本（改過）"]


def test_new_items_get_is_new_and_matched_old_items_keep_id_and_is_done(env):
    """驗收 3，以及「沿用舊項目的 id 與 is_done，內容以新結果更新」。"""
    mid = seed()
    a2 = action(mid, "確認部署方式")
    sql("UPDATE action_items SET is_done=1 WHERE id=?", (a2["id"],))
    start(mid, fn=llm_result(
        actions=[a_new("確認部署方式（改用 Docker）", None, owner="小華", due="下週三"),
                 a_new("完全不同的全新待辦事項", 1)],
        decisions=[{"content": "全新的決議事項內容", "source_idx": 0}]))
    res = db.get_result(mid)
    kept = by_id(mid, a2["id"])
    assert kept["is_done"] is True and kept["task"] == "確認部署方式（改用 Docker）"
    assert kept["owner"] == "小華" and kept["due"] == "下週三" and kept["is_new"] is False
    fresh = next(a for a in res["action_items"] if a["task"] == "完全不同的全新待辦事項")
    assert fresh["is_new"] is True and fresh["origin"] == "ai" and fresh["edited_by_user"] is False
    assert fresh["is_done"] is False and fresh["source_idx"] == 1 and fresh["source_sec"] == 5.0   # K5：秒數由伺服器回填
    new_decision = next(d for d in res["decisions"] if d["content"] == "全新的決議事項內容")
    assert new_decision["is_new"] is True and new_decision["source_sec"] == 0.0


def test_unlocked_undone_old_items_without_a_new_counterpart_are_deleted(env):
    mid = seed()
    start(mid, fn=llm_result(actions=[a_new("補齊測試資料", 2)], decisions=[]))
    tasks = [a["task"] for a in db.get_result(mid)["action_items"]]
    assert tasks == ["補齊測試資料"]                          # A2、A3 沒有對應的新項目、未鎖定、未完成 → 刪除
    assert db.get_result(mid)["decisions"] == []


def test_locked_items_survive_even_when_llm_returns_nothing(env):
    mid = seed()
    sql("UPDATE decisions SET edited_by_user=1 WHERE content LIKE '每週三%'")
    start(mid, fn=llm_result(actions=[], decisions=[]))
    assert [d["content"] for d in db.get_result(mid)["decisions"]] == ["每週三固定開會"]


def test_item_order_is_stable_and_new_items_are_appended(env):
    mid = seed()
    ids = [a["id"] for a in db.get_result(mid)["action_items"]]
    start(mid, fn=llm_result(actions=[a_new("補齊測試資料", 2), a_new("確認部署方式", None),
                                      a_new("整理會議紀錄並寄出", 3), a_new("新增的第四件事情啊", 1)]))
    after = db.get_result(mid)["action_items"]
    assert [a["id"] for a in after][:3] == ids and after[3]["task"] == "新增的第四件事情啊"


def test_invalid_source_idx_from_llm_becomes_unconfirmed_k5(env):
    mid = seed()
    start(mid, fn=llm_result(actions=[a_new("來源編號不存在的待辦事項", 999, source_sec=123.0)]))
    item = action(mid, "來源編號不存在的待辦事項")
    assert item["source_idx"] is None and item["source_sec"] is None


def test_no_timestamps_meeting_source_sec_is_zero(env):
    mid = seed(has_timestamps=False)
    start(mid, fn=llm_result(actions=[a_new("沒有時間戳記的待辦事項", 2)]))
    item = action(mid, "沒有時間戳記的待辦事項")
    assert item["source_idx"] == 2 and item["source_sec"] == 0.0


# ======================================================================
# A. 摘要：edited_by_user 與 rewrite_summary
# ======================================================================

def summary_of(mid):
    return db.get_result(mid)["summary"]


def test_unedited_summary_is_fully_replaced_including_open_questions(env):
    mid = seed()
    before = store.get_generated_at(mid)
    sql("UPDATE summaries SET generated_at='2020-01-01T00:00:00+00:00' WHERE meeting_id=?", (mid,))
    start(mid, fn=llm_result())
    s = summary_of(mid)
    assert s["overview"] == "新概要" and [p["text"] for p in s["key_points"]] == ["新重點"]
    assert s["key_points"][0]["source_sec"] == 5.0 and [q["text"] for q in s["open_questions"]] == ["新的待確認事項"]
    assert s["edited_by_user"] is False
    assert store.get_generated_at(mid) > "2020-01-01T00:00:00+00:00" and before is not None


def test_human_edited_summary_is_kept_by_default_but_open_questions_are_refreshed(env):
    mid = seed()
    sql("UPDATE summaries SET overview='人工改過的概要', edited_by_user=1 WHERE meeting_id=?", (mid,))
    start(mid, fn=llm_result())
    s = summary_of(mid)
    assert s["overview"] == "人工改過的概要" and [p["text"] for p in s["key_points"]] == ["原重點一", "原重點二"]
    assert s["edited_by_user"] is True
    assert [q["text"] for q in s["open_questions"]] == ["新的待確認事項"]      # 待確認事項沒有人工編輯入口，一律更新


def test_rewrite_summary_overwrites_human_summary_and_clears_the_flag(env):
    mid = seed()
    sql("UPDATE summaries SET overview='人工改過的概要', edited_by_user=1 WHERE meeting_id=?", (mid,))
    start(mid, rewrite=True, fn=llm_result())
    s = summary_of(mid)
    assert s["overview"] == "新概要" and s["edited_by_user"] is False


def test_rewrite_summary_never_touches_locked_actions_and_decisions(env):
    mid = seed()
    a1 = action(mid, "補齊測試資料")
    sql("UPDATE action_items SET edited_by_user=1 WHERE id=?", (a1["id"],))
    start(mid, rewrite=True, fn=llm_result(actions=[], decisions=[]))
    assert by_id(mid, a1["id"])["task"] == "補齊測試資料"


def test_success_clears_previous_error_message_and_sets_done(env):
    mid = seed()
    sql("UPDATE meetings SET error_message='上次失敗' WHERE id=?", (mid,))
    start(mid, fn=llm_result())
    m = db.get_meeting(mid)
    assert (m["status"], m["error_message"], m["failed_stage"]) == ("done", None, None)


# ======================================================================
# A. 驗收 4：失敗時資料完全不變
# ======================================================================

def failing(exc):
    def fn(meeting, segments):
        raise exc
    return fn


def test_llm_failure_leaves_everything_unchanged_and_returns_to_done(env):
    mid = seed()
    sql("UPDATE action_items SET edited_by_user=1 WHERE task='補齊測試資料'")
    sql("UPDATE summaries SET edited_by_user=1 WHERE meeting_id=?", (mid,))
    before = snapshot(mid)
    msg = "Gemini 額度或速率已達上限（HTTP 429）"
    assert start(mid, fn=failing(gemini.GeminiError(msg))) is False
    after = snapshot(mid)
    assert after["result"] == before["result"] and after["generated_at"] == before["generated_at"]
    assert (after["status"], after["error_message"]) == ("done", msg)
    assert db.get_meeting(mid)["failed_stage"] is None


def test_failure_message_is_cleared_by_the_next_success(env):
    mid = seed()
    start(mid, fn=failing(gemini.GeminiError("暫時失敗")))
    assert db.get_meeting(mid)["error_message"] == "暫時失敗"
    start(mid, fn=llm_result())
    assert db.get_meeting(mid)["error_message"] is None


def test_unexpected_error_message_and_log_do_not_leak_content(env, caplog):
    mid = seed()
    caplog.set_level(logging.DEBUG)
    start(mid, fn=failing(RuntimeError("這是機密的逐字稿內容")))
    m = db.get_meeting(mid)
    assert m["status"] == "done" and "RuntimeError" in m["error_message"]
    assert "機密" not in m["error_message"] and "機密" not in caplog.text


def test_missing_api_key_fails_cleanly_without_calling_the_summarizer(env, monkeypatch):
    mid = seed()
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    called = []
    assert start(mid, fn=lambda m, s: called.append(1)) is False
    assert not called and db.get_meeting(mid)["error_message"] == config.KEY_MISSING_MESSAGE
    assert db.get_meeting(mid)["status"] == "done"


def test_fake_llm_does_not_need_a_key(env, monkeypatch):
    mid = seed()
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "FAKE_LLM", True)
    assert start(mid, fn=llm_result()) is True


def test_error_inside_the_merge_transaction_rolls_back_everything(env, monkeypatch):
    """決議的合併規劃丟例外時，已經套用的待辦變更也要一起回滾（單一交易）。"""
    mid = seed()
    before = snapshot(mid)
    real_planner = regenerate._planner            # 先保存原函式：替身裡呼叫被替換後的名稱會無限遞迴

    def planner(kind, old, new):
        if kind == "decision":
            raise RuntimeError("boom")
        return real_planner(kind, old, new)

    monkeypatch.setattr(regenerate, "_planner", planner)
    assert start(mid, fn=llm_result(actions=[a_new("全新的待辦事項內容", 0)], decisions=[])) is False
    after = snapshot(mid)
    assert after["result"] == before["result"] and after["generated_at"] == before["generated_at"]
    assert after["status"] == "done" and "RuntimeError" in after["error_message"]


def test_meeting_deleted_during_regeneration_is_a_quiet_noop(env):
    mid = seed()
    store.begin_regeneration(mid)
    db.delete_meeting(mid)
    assert regenerate.run_regeneration(mid, summarize=llm_result()) is False
    assert rows("SELECT * FROM action_items") == [] and rows("SELECT * FROM summaries") == []


def test_apply_refuses_when_status_is_no_longer_summarizing(env):
    mid = seed()                      # done：沒有人開始重新生成
    with pytest.raises(store.NotRegenerable):
        store.apply_regeneration(mid, overview="x", key_points=[], open_questions=[], action_items=[],
                                 decisions=[], rewrite_summary=False, planner=regenerate._planner)
    assert summary_of(mid)["overview"] == "原概要"


def test_fail_regeneration_does_not_overwrite_a_done_meeting(env):
    mid = seed()
    assert store.fail_regeneration(mid, "不該寫入") is False
    assert db.get_meeting(mid)["error_message"] is None


# ======================================================================
# A. 狀態轉換與競態
# ======================================================================

def test_begin_regeneration_is_atomic_second_call_is_refused(env):
    mid = seed()
    store.begin_regeneration(mid)
    assert db.get_meeting(mid)["status"] == "summarizing"
    with pytest.raises(store.NotRegenerable) as e:
        store.begin_regeneration(mid)
    assert e.value.status == "summarizing"


def test_begin_regeneration_race_exactly_one_wins(env):
    mid = seed()
    results = []
    barrier = threading.Barrier(2)

    def go():
        barrier.wait()
        try:
            store.begin_regeneration(mid)
            results.append("ok")
        except store.NotRegenerable:
            results.append("refused")

    threads = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    assert sorted(results) == ["ok", "refused"]


@pytest.mark.parametrize("status", ["queued", "transcribing", "summarizing", "transcribed", "failed"])
def test_begin_regeneration_refuses_every_state_but_done(env, status):
    mid = seed()
    sql("UPDATE meetings SET status=? WHERE id=?", (status, mid))
    with pytest.raises(store.NotRegenerable):
        store.begin_regeneration(mid)


def test_begin_regeneration_refuses_missing_meeting_and_done_without_summary(env):
    with pytest.raises(store.NotRegenerable) as e:
        store.begin_regeneration("nope")
    assert e.value.status is None
    mid = seed()
    sql("DELETE FROM summaries WHERE meeting_id=?", (mid,))
    with pytest.raises(store.NotRegenerable):
        store.begin_regeneration(mid)


def test_begin_retry_only_for_failed_without_summary(env):
    mid = seed()
    sql("UPDATE meetings SET status='failed', failed_stage='summarizing', error_message='x' WHERE id=?", (mid,))
    with pytest.raises(store.NotRegenerable):                     # 失敗但有摘要列：不是 retry 路徑
        store.begin_retry(mid)
    sql("DELETE FROM summaries WHERE meeting_id=?", (mid,))
    store.begin_retry(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["failed_stage"], m["error_message"]) == ("queued", None, None)
    with pytest.raises(store.NotRegenerable):                     # 第二次：已是 queued
        store.begin_retry(mid)


def test_m04_edit_between_begin_and_apply_is_refused_by_status(env):
    """M04 的 _begin 在 BEGIN IMMEDIATE 內重驗狀態：重新生成開始後，編輯會得到 409（NotEditable）。"""
    from app.db import editing
    mid = seed()
    store.begin_regeneration(mid)
    with pytest.raises(editing.NotEditable):
        editing.add_decision(mid, content="重新產生期間的編輯")


# ======================================================================
# A. 驗收 5：中斷與 R-1（資料層）
# ======================================================================

def test_restart_during_regeneration_returns_to_done_and_keeps_human_content(env):
    """驗收 5：重新生成中途重啟服務：人工內容仍在、狀態回 done、按「重新產生」可再試。"""
    mid = seed()
    a1 = action(mid, "補齊測試資料")
    sql("UPDATE action_items SET task='人工改過的待辦', edited_by_user=1 WHERE id=?", (a1["id"],))
    sql("UPDATE summaries SET overview='人工概要', edited_by_user=1 WHERE meeting_id=?", (mid,))
    before = db.get_result(mid)
    store.begin_regeneration(mid)                 # 背景任務跑到一半…
    assert db.repair_interrupted() == 1           # …服務重啟
    m = db.get_meeting(mid)
    assert (m["status"], m["failed_stage"], m["error_message"]) == ("done", None, "重新產生被中斷，原內容未變動")
    assert db.get_result(mid) == before           # 內容完全不變
    assert start(mid, fn=llm_result(actions=[])) is True      # 可以再試
    assert db.get_meeting(mid)["error_message"] is None
    assert by_id(mid, a1["id"])["task"] == "人工改過的待辦"


def test_repair_interrupted_still_marks_first_time_summarizing_as_failed(env):
    """沒有摘要列的 summarizing（第一次生成被中斷）維持原行為：failed，可按重試。"""
    db.create_meeting(id="fresh", title="t", meeting_date="2026-11-24", participants=[], audio_path="",
                      duration_sec=None, input_type="transcript", segments=SEGMENTS)
    db.set_status("fresh", "summarizing")
    seed("old")
    store.begin_regeneration("old")
    assert db.repair_interrupted() == 2
    assert (db.get_meeting("fresh")["status"], db.get_meeting("fresh")["failed_stage"]) == ("failed", "summarizing")
    assert db.get_meeting("old")["status"] == "done"


def test_repair_interrupted_does_not_touch_idle_meetings(env):
    mid = seed()
    assert db.repair_interrupted() == 0
    assert db.get_meeting(mid)["status"] == "done" and db.get_meeting(mid)["error_message"] is None


# ======================================================================
# A. 請求解析、狀態分類、過時判斷
# ======================================================================

@pytest.mark.parametrize("body,expected", [
    (None, False), ({}, False), ({"rewrite_summary": False}, False), ({"rewrite_summary": True}, True),
])
def test_parse_request_accepts(body, expected):
    assert regenerate.parse_request(body) is expected


@pytest.mark.parametrize("body", [
    {"rewrite_summary": "true"}, {"rewrite_summary": 1}, {"rewrite_summary": None}, {"other": 1},
    {"rewrite_summary": True, "x": 1}, [], "x", 5,
])
def test_parse_request_rejects_with_422(body):
    with pytest.raises(regenerate.RegenerateRefused) as e:
        regenerate.parse_request(body)
    assert (e.value.code, e.value.status) == ("VALIDATION_ERROR", 422)


def test_parse_request_error_does_not_echo_user_field_names():
    with pytest.raises(regenerate.RegenerateRefused) as e:
        regenerate.parse_request({"機密欄位": 1})
    assert "機密欄位" not in e.value.message


@pytest.mark.parametrize("status,has,expected", [("done", True, "regenerate"), ("failed", False, "retry")])
def test_classify_accepts(status, has, expected):
    assert regenerate.classify(status, has) == expected


@pytest.mark.parametrize("status,has", [
    ("failed", True), ("queued", False), ("transcribing", False), ("summarizing", True), ("summarizing", False),
    ("transcribed", False), ("done", False),
])
def test_classify_refuses_with_409_invalid_state(status, has):
    with pytest.raises(regenerate.RegenerateRefused) as e:
        regenerate.classify(status, has)
    assert (e.value.code, e.value.status) == ("INVALID_STATE", 409)


@pytest.mark.parametrize("edited,generated,expected", [
    ("2026-11-24T10:00:01+00:00", "2026-11-24T10:00:00+00:00", True),
    ("2026-11-24T10:00:00+00:00", "2026-11-24T10:00:00+00:00", False),        # 相等：不算過時
    ("2026-11-24T09:59:59+00:00", "2026-11-24T10:00:00+00:00", False),
    (None, "2026-11-24T10:00:00+00:00", False), ("2026-11-24T10:00:00+00:00", None, False),
    (None, None, False), ("", "2026-11-24T10:00:00+00:00", False), ("亂寫", "2026-11-24T10:00:00+00:00", False),
    ("2026-11-24T10:00:01", "2026-11-24T10:00:00+00:00", True),               # 沒有時區視為 UTC
    ("2026-11-24T18:00:01+08:00", "2026-11-24T10:00:00+00:00", True),         # 不同時區要換算後比較
    ("2026-11-24T18:00:00+08:00", "2026-11-24T10:00:00+00:00", False),
    (12345, "2026-11-24T10:00:00+00:00", False),
])
def test_summary_stale(edited, generated, expected):
    assert regenerate.summary_stale(edited, generated) is expected


def test_add_summary_stale_view_adds_only_new_fields(env):
    mid = seed()
    meeting = db.get_meeting(mid)
    keys = set(meeting)
    regenerate.add_summary_stale(meeting)
    assert set(meeting) - keys == {"summary_stale", "generated_at"}
    assert meeting["summary_stale"] is False and meeting["generated_at"] == store.get_generated_at(mid)
    sql("UPDATE meetings SET transcript_edited_at='2999-01-01T00:00:00+00:00' WHERE id=?", (mid,))
    meeting = db.get_meeting(mid)
    regenerate.add_summary_stale(meeting)
    assert meeting["summary_stale"] is True


def test_view_registration_survives_hooks_read_only_check(env):
    """K2：meeting_view 只能加欄位。確認 hooks.run_meeting_views 不會把我們的欄位當成「修改既有欄位」而還原。"""
    from app import hooks
    mid = seed()
    saved = hooks.snapshot()
    try:
        hooks.add_meeting_view(regenerate.add_summary_stale)
        meeting = db.get_meeting(mid)
        added = hooks.run_meeting_views(meeting)
        assert {"summary_stale", "generated_at"} <= added
    finally:
        hooks.restore(saved)


def test_retry_blocker(env, tmp_path):
    assert regenerate.retry_blocker({"transcript_complete": True, "audio_path": ""}) is None
    assert "音檔" in regenerate.retry_blocker({"transcript_complete": False, "audio_path": ""})
    assert "音檔" in regenerate.retry_blocker({"transcript_complete": False, "audio_path": str(tmp_path / "x.wav")})
    f = tmp_path / "a.wav"
    f.write_bytes(b"x")
    assert regenerate.retry_blocker({"transcript_complete": False, "audio_path": str(f)}) is None


def test_merge_threshold_default_and_env_clamp(monkeypatch):
    assert config.MERGE_SIM_THRESHOLD == 0.6
    for raw, expected in [("0.75", 0.75), ("", 0.6), ("abc", 0.6), ("1.5", 0.6), ("-0.1", 0.6), ("0", 0.0), ("1", 1.0)]:
        monkeypatch.setenv("MERGE_SIM_THRESHOLD", raw)
        assert config._unit_float("MERGE_SIM_THRESHOLD", 0.6) == expected


def test_planner_reads_threshold_at_call_time(env, monkeypatch):
    """門檻從 config 讀（呼叫時才讀，方便校正與測試覆寫）。"""
    mid = seed()
    monkeypatch.setattr(config, "MERGE_SIM_THRESHOLD", 1.0)       # 只有完全相同才算同一項
    start(mid, fn=llm_result(actions=[a_new("補齊測試資料吧", 2)]))
    assert [a["task"] for a in db.get_result(mid)["action_items"]] == ["補齊測試資料吧"]
    assert all(a["is_new"] for a in db.get_result(mid)["action_items"])


# ======================================================================
# B. 管線（R-1）：prepare_retry、run_meeting
# ======================================================================

@pytest.fixture()
def pipeline_mod():
    pytest.importorskip("pydantic")
    from app.services import pipeline
    return pipeline


def test_prepare_retry_does_not_clear_an_existing_summary(env, pipeline_mod):
    """R-1：已有摘要列時不得 clear_summary()。"""
    mid = seed()
    a1 = action(mid, "補齊測試資料")
    sql("UPDATE action_items SET edited_by_user=1 WHERE id=?", (a1["id"],))
    sql("UPDATE meetings SET status='failed', failed_stage='summarizing', error_message='舊版留下的' WHERE id=?", (mid,))
    before = db.get_result(mid)
    pipeline_mod.prepare_retry(db.get_meeting(mid))
    assert db.get_result(mid) == before
    m = db.get_meeting(mid)
    assert (m["status"], m["error_message"]) == ("queued", None)


def test_prepare_retry_without_summary_behaves_as_before(env, pipeline_mod):
    db.create_meeting(id="x", title="t", meeting_date="2026-11-24", participants=[], audio_path="",
                      duration_sec=None, input_type="transcript", segments=SEGMENTS)
    db.fail_meeting("x", "summarizing", "boom")
    pipeline_mod.prepare_retry(db.get_meeting("x"))
    assert db.get_meeting("x")["status"] == "queued" and not store.has_summary("x")


def test_retry_of_legacy_failed_meeting_with_summary_merges_instead_of_overwriting(env, pipeline_mod, monkeypatch):
    """舊版把被中斷的重新產生標成 failed：按重試後，人工內容仍在（走合併，不是第一次生成的覆蓋）。"""
    mid = seed()
    a1 = action(mid, "補齊測試資料")
    sql("UPDATE action_items SET task='人工改過的待辦', edited_by_user=1 WHERE id=?", (a1["id"],))
    sql("UPDATE meetings SET status='failed', failed_stage='summarizing', error_message='舊版留下的' WHERE id=?", (mid,))
    from app.services import postprocess
    monkeypatch.setattr(postprocess, "summarize", llm_result(actions=[a_new("全新的另一件事情", 0)]))
    pipeline_mod.prepare_retry(db.get_meeting(mid))
    pipeline_mod.run_meeting(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["error_message"]) == ("done", None)
    tasks = {a["task"]: a for a in db.get_result(mid)["action_items"]}
    assert "人工改過的待辦" in tasks and tasks["全新的另一件事情"]["is_new"] is True


def test_retry_of_legacy_failed_meeting_with_summary_that_fails_keeps_data_and_returns_to_done(env, pipeline_mod, monkeypatch):
    mid = seed()
    sql("UPDATE action_items SET edited_by_user=1 WHERE task='補齊測試資料'")
    sql("UPDATE meetings SET status='failed', failed_stage='summarizing', error_message='舊版留下的' WHERE id=?", (mid,))
    from app.services import postprocess
    monkeypatch.setattr(postprocess, "summarize", failing(gemini.GeminiError("Gemini 暫時無法使用（HTTP 503）")))
    before = db.get_result(mid)
    pipeline_mod.prepare_retry(db.get_meeting(mid))
    pipeline_mod.run_meeting(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["error_message"]) == ("done", "Gemini 暫時無法使用（HTTP 503）")
    assert db.get_result(mid) == before


# ======================================================================
# C. API（需要 fastapi、httpx）
# ======================================================================

@pytest.fixture()
def client(env):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)          # 不進入 lifespan


def url(mid="m1", path=""):
    return f"/api/meetings/{mid}{path}"


def error(r):
    body = r.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}      # K10：統一格式
    return body["error"]


def settle(client, mid="m1"):
    """等背景任務結束（不假設 TestClient 會同步跑完它們，避免在 CI 上出現不穩定的測試）。"""
    m = {}
    for _ in range(200):
        m = client.get(url(mid)).json()
        if m["status"] not in ("queued", "transcribing", "summarizing"):
            return m
        time.sleep(0.05)
    return m


def patch_llm(monkeypatch, fn):
    from app.services import postprocess
    monkeypatch.setattr(postprocess, "summarize", fn)


def test_api_regenerate_done_meeting_returns_202_and_merges(client, monkeypatch):
    mid = seed()
    sql("UPDATE action_items SET edited_by_user=1, task='人工改過的待辦' WHERE task='補齊測試資料'")
    patch_llm(monkeypatch, llm_result(actions=[a_new("全新的另一件事情", 0)]))
    r = client.post(url(mid, "/regenerate"))
    assert r.status_code == 202 and r.json() == {"id": mid, "status": "summarizing"}
    m = settle(client, mid)
    assert m["status"] == "done" and m["error_message"] is None
    tasks = {a["task"]: a for a in m["action_items"]}
    assert tasks["人工改過的待辦"]["edited_by_user"] is True and tasks["全新的另一件事情"]["is_new"] is True
    assert m["summary_stale"] is False and m["generated_at"]


def test_api_regenerate_accepts_rewrite_summary_true(client, monkeypatch):
    mid = seed()
    sql("UPDATE summaries SET overview='人工概要', edited_by_user=1 WHERE meeting_id=?", (mid,))
    patch_llm(monkeypatch, llm_result())
    assert client.post(url(mid, "/regenerate"), json={"rewrite_summary": True}).status_code == 202
    assert settle(client, mid)["summary"]["overview"] == "新概要"


def test_api_regenerate_keeps_human_summary_by_default(client, monkeypatch):
    mid = seed()
    sql("UPDATE summaries SET overview='人工概要', edited_by_user=1 WHERE meeting_id=?", (mid,))
    patch_llm(monkeypatch, llm_result())
    assert client.post(url(mid, "/regenerate"), json={}).status_code == 202
    assert settle(client, mid)["summary"]["overview"] == "人工概要"


def test_api_llm_failure_keeps_data_status_done_and_reports_reason(client, monkeypatch):
    """驗收 4（API 層）：資料完全不變、狀態 done、error_message 給橫幅用。"""
    mid = seed()
    before = client.get(url(mid)).json()
    patch_llm(monkeypatch, failing(gemini.GeminiError("Gemini 額度或速率已達上限（HTTP 429）")))
    assert client.post(url(mid, "/regenerate")).status_code == 202
    after = settle(client, mid)
    assert after["status"] == "done" and after["error_message"] == "Gemini 額度或速率已達上限（HTTP 429）"
    for key in ("summary", "action_items", "decisions", "transcript"):
        assert after[key] == before[key]


def test_api_get_during_regeneration_still_returns_existing_result(client):
    """驗收 6（O-4）：重新生成期間 GET 仍回傳既有結果。"""
    mid = seed()
    store.begin_regeneration(mid)                           # summarizing 且有摘要列
    m = client.get(url(mid)).json()
    assert m["status"] == "summarizing"
    assert m["summary"]["overview"] == "原概要" and len(m["action_items"]) == 3 and len(m["decisions"]) == 2
    assert len(m["transcript"]) == 4


def test_api_first_time_summarizing_still_has_no_result(client):
    """沒有摘要列的 summarizing（第一次生成中）維持原行為：只回傳逐字稿。"""
    db.create_meeting(id="fresh", title="t", meeting_date="2026-11-24", participants=[], audio_path="",
                      duration_sec=None, input_type="transcript", segments=SEGMENTS)
    db.set_status("fresh", "summarizing")
    m = client.get(url("fresh")).json()
    assert m["summary"] is None and m["action_items"] is None and len(m["transcript"]) == 4


def test_api_second_click_while_regenerating_is_409(client):
    """重複點擊第二次回 409。"""
    mid = seed()
    store.begin_regeneration(mid)                           # 第一次點擊已轉為 summarizing
    r = client.post(url(mid, "/regenerate"))
    assert r.status_code == 409 and error(r)["code"] == "INVALID_STATE"


@pytest.mark.parametrize("status", ["queued", "transcribing", "transcribed"])
def test_api_regenerate_refused_for_other_states(client, status):
    mid = seed()
    sql("UPDATE meetings SET status=? WHERE id=?", (status, mid))
    r = client.post(url(mid, "/regenerate"))
    assert r.status_code == 409 and error(r)["code"] == "INVALID_STATE"


def test_api_regenerate_refused_for_failed_with_summary(client):
    mid = seed()
    sql("UPDATE meetings SET status='failed', failed_stage='summarizing' WHERE id=?", (mid,))
    assert client.post(url(mid, "/regenerate")).status_code == 409
    assert client.get(url(mid)).json()["status"] == "failed"      # 什麼都沒動


def test_api_failed_without_summary_is_equivalent_to_retry(client, monkeypatch):
    from app.services import llm
    from helpers import good_output
    db.create_meeting(id="f1", title="t", meeting_date="2026-11-24", participants=[], audio_path="",
                      duration_sec=None, input_type="transcript", segments=SEGMENTS)
    db.fail_meeting("f1", "summarizing", "boom")
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output())
    r = client.post(url("f1", "/regenerate"))
    assert r.status_code == 202 and r.json() == {"id": "f1", "status": "queued"}
    assert settle(client, "f1")["status"] == "done"


def test_api_failed_without_summary_and_without_audio_is_409(client):
    db.create_meeting(id="f2", title="t", meeting_date="2026-11-24", participants=[], audio_path="/nonexistent.wav",
                      duration_sec=None, input_type="audio")
    db.fail_meeting("f2", "transcribing", "boom")
    r = client.post(url("f2", "/regenerate"))
    assert r.status_code == 409 and "音檔" in error(r)["message"]


def test_api_unknown_meeting_is_404(client):
    r = client.post(url("nope", "/regenerate"))
    assert r.status_code == 404 and error(r)["code"] == "NOT_FOUND"


@pytest.mark.parametrize("body", [{"rewrite_summary": "yes"}, {"x": 1}, [1], "text"])
def test_api_bad_body_is_422_after_state_check(client, body):
    mid = seed()
    r = client.post(url(mid, "/regenerate"), json=body)
    assert r.status_code == 422 and error(r)["code"] == "VALIDATION_ERROR"
    assert client.get(url(mid)).json()["status"] == "done"        # 驗證失敗不改狀態


def test_api_processing_meeting_with_bad_body_is_409_not_422(client):
    mid = seed()
    sql("UPDATE meetings SET status='queued' WHERE id=?", (mid,))
    r = client.post(url(mid, "/regenerate"), json={"x": 1})
    assert r.status_code == 409


def test_api_summary_stale_flag_and_cleared_by_regeneration(client, monkeypatch):
    mid = seed()
    assert client.get(url(mid)).json()["summary_stale"] is False
    sql("UPDATE meetings SET transcript_edited_at='2999-01-01T00:00:00+00:00' WHERE id=?", (mid,))
    m = client.get(url(mid)).json()
    assert m["summary_stale"] is True and m["generated_at"]
    assert "transcript_edited_at" not in m                     # 資料庫欄位不外洩
    sql("UPDATE meetings SET transcript_edited_at='2000-01-01T00:00:00+00:00' WHERE id=?", (mid,))
    assert client.get(url(mid)).json()["summary_stale"] is False


def test_api_summary_stale_is_false_for_meetings_without_summary(client):
    db.create_meeting(id="t1", title="t", meeting_date="2026-11-24", participants=[], audio_path="",
                      duration_sec=None, input_type="transcript", segments=SEGMENTS, want_summary=False)
    m = client.get(url("t1")).json()
    assert m["summary_stale"] is False and m["generated_at"] is None


def test_api_edit_endpoints_are_refused_while_regenerating(client):
    """K7：重新生成中所有修改類端點回 409（M04 的寫入在交易內重驗狀態）。"""
    mid = seed()
    store.begin_regeneration(mid)
    r = client.post(url(mid, "/action-items"), json={"task": "x"})
    assert r.status_code == 409 and error(r)["code"] == "INVALID_STATE"
    assert client.patch(url(mid, "/summary"), json={"overview": "x"}).status_code == 409


def test_api_regenerate_route_is_registered_and_does_not_break_existing_routes():
    pytest.importorskip("fastapi")
    from app.main import app
    paths = app.openapi()["paths"]
    assert "post" in paths["/api/meetings/{meeting_id}/regenerate"]
    assert "post" in paths["/api/meetings/{meeting_id}/retry"]
