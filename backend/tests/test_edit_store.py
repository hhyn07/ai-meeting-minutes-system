"""M04 db/editing.py：以真實 SQLite 驗證寫入、鎖定、交易與狀態守門（不需要 FastAPI）。

對應規格書 §5.6 驗收 1～4 的資料層部分；K4 鎖定、K5 來源回填、K7「done 才能編輯」。
"""
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db  # noqa: E402
from app.db import editing  # noqa: E402
from app.services import edit_rules as rules  # noqa: E402

SEGMENTS = [{"start": 0.0, "end": 5.0, "speaker": "小明", "text": "第零句"},
            {"start": 5.0, "end": 12.0, "speaker": "小華", "text": "第一句"},
            {"start": 12.0, "end": 20.0, "speaker": "小明", "text": "第二句"},
            {"start": 20.0, "end": 26.0, "speaker": "小華", "text": "第三句"}]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    return tmp_path


def seed(mid="m1", *, has_timestamps=True, status="done"):
    db.create_meeting(id=mid, title="測試", meeting_date="2026-11-22", participants=[], audio_path="",
                      duration_sec=26, input_type="transcript", has_timestamps=has_timestamps,
                      segments=SEGMENTS)
    db.save_summary(mid, "原概要", [{"text": "原重點一", "source_idx": 1}, "原重點二"],
                    [{"owner": "小明", "task": "原待辦一", "due": "下週五", "source_idx": 2, "source_sec": 12.0},
                     {"owner": "未指定", "task": "原待辦二", "due": None, "source_idx": None, "source_sec": None}],
                    [{"content": "原決議", "source_idx": 3, "source_sec": 20.0}])
    if status != "done":
        db.set_status(mid, status)
    return mid


def sql(statement, params=()):
    """直接對資料庫下 SQL（模擬 M05 等其他模組的寫入，或檢查實際儲存的欄位）。"""
    conn = sqlite3.connect(config.db_path())
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            return [dict(r) for r in conn.execute(statement, params).fetchall()]
    finally:
        conn.close()


def action_ids(mid="m1"):
    return [a["id"] for a in db.get_result(mid)["action_items"]]


def planner(kind, **changes):
    return lambda current: rules.plan_update(kind, current, changes)


# ---------- get_result：新欄位對外提供 ----------

def test_get_result_exposes_k1_flags_with_defaults(env):
    seed()
    r = db.get_result("m1")
    a = r["action_items"][0]
    assert (a["edited_by_user"], a["is_new"], a["origin"], a["due_date"], a["is_done"]) == (False, False, "ai", None, False)
    assert set(a) == {"id", "owner", "task", "due", "due_date", "is_done", "source_sec", "source_idx",
                      "edited_by_user", "is_new", "origin"}
    d = r["decisions"][0]
    assert (d["edited_by_user"], d["is_new"], d["origin"]) == (False, False, "ai")
    assert r["summary"]["edited_by_user"] is False
    assert r["action_items"][1]["source_sec"] is None          # K5：內部的 -1 不外洩


def test_legacy_rows_without_flags_read_as_ai_unlocked(env):
    """遷移前的舊資料（欄位取預設值）：不鎖定、不是新的、來源為 ai。"""
    seed()
    sql("INSERT INTO action_items (meeting_id, task, source_sec) VALUES ('m1', '舊待辦', 65)")
    old = db.get_result("m1")["action_items"][-1]
    assert old["origin"] == "ai" and not old["edited_by_user"] and not old["is_new"] and old["source_sec"] == 65


# ---------- 摘要 ----------

def test_update_overview_locks_summary_and_persists(env):
    seed()
    out = editing.update_summary("m1", "人工改過的概要", None)
    assert out["overview"] == "人工改過的概要" and out["edited_by_user"] is True
    assert sql("SELECT edited_by_user FROM summaries")[0]["edited_by_user"] == 1
    again = db.get_result("m1")["summary"]
    assert again["overview"] == "人工改過的概要" and again["edited_by_user"] is True
    assert [p["text"] for p in again["key_points"]] == ["原重點一", "原重點二"]      # 沒送 key_points＝不動


def test_update_summary_without_difference_does_not_lock_or_write(env):
    seed()
    before = db.get_meeting("m1")["updated_at"]
    sql("UPDATE meetings SET updated_at='2000-01-01T00:00:00+00:00' WHERE id='m1'")
    out = editing.update_summary("m1", "原概要", [{"text": "原重點一", "source_idx": 1},
                                                  {"text": "原重點二", "source_idx": None}])
    assert out["edited_by_user"] is False
    assert sql("SELECT edited_by_user FROM summaries")[0]["edited_by_user"] == 0
    assert db.get_meeting("m1")["updated_at"] == "2000-01-01T00:00:00+00:00" and before


def test_key_points_replace_whole_list_and_fill_source_sec(env):
    seed()
    out = editing.update_summary("m1", None, [{"text": "新一", "source_idx": 2}, {"text": "新二", "source_idx": 0},
                                              {"text": "新三", "source_idx": None}])
    assert [(p["text"], p["source_idx"], p["source_sec"]) for p in out["key_points"]] == [
        ("新一", 2, 12.0), ("新二", 0, 0.0), ("新三", None, None)]      # K5：秒數依該句 start_sec
    assert db.get_result("m1")["summary"]["key_points"] == out["key_points"]
    assert out["edited_by_user"] is True


def test_key_point_source_sec_is_zero_without_timestamps(env):
    seed(has_timestamps=False)
    out = editing.update_summary("m1", None, [{"text": "新", "source_idx": 2}])
    assert out["key_points"][0]["source_sec"] == 0.0


def test_bad_source_idx_rolls_back_everything(env):
    seed()
    with pytest.raises(editing.BadSource) as e:
        editing.update_summary("m1", "不該寫入的概要", [{"text": "a", "source_idx": 1}, {"text": "b", "source_idx": 99}])
    assert e.value.idx == 99
    s = db.get_result("m1")["summary"]
    assert s["overview"] == "原概要" and s["edited_by_user"] is False
    assert [p["text"] for p in s["key_points"]] == ["原重點一", "原重點二"]


def test_summary_edit_keeps_open_questions(env):
    seed()
    sql("UPDATE summaries SET open_questions=?", ('[{"text": "待確認", "source_idx": 1, "source_sec": 5.0}]',))
    out = editing.update_summary("m1", "新", None)
    assert out["open_questions"] == [{"text": "待確認", "source_idx": 1, "source_sec": 5.0}]
    assert db.get_result("m1")["summary"]["open_questions"] == out["open_questions"]


def test_summary_row_missing_is_not_found(env):
    seed()
    sql("DELETE FROM summaries WHERE meeting_id='m1'")
    with pytest.raises(editing.NotFound):
        editing.update_summary("m1", "x", None)


# ---------- 待辦：新增 ----------

def test_add_action_is_manual_locked_without_source(env):
    seed()
    item = editing.add_action("m1", task="手動新增", owner="未指定", due=None, due_date="2026-12-01")
    assert (item["origin"], item["edited_by_user"], item["is_new"], item["is_done"]) == ("manual", False, False, False)
    assert (item["source_idx"], item["source_sec"], item["due_date"]) == (None, None, "2026-12-01")
    assert rules.is_locked(item)                                   # K4：origin = manual ＝ 鎖定
    assert sql("SELECT source_sec FROM action_items WHERE id=?", (item["id"],))[0]["source_sec"] == -1   # 內部表示
    assert db.get_result("m1")["action_items"][-1] == item


def test_add_decision_is_manual(env):
    seed()
    d = editing.add_decision("m1", content="手動決議")
    assert (d["origin"], d["source_idx"], d["source_sec"], d["is_new"]) == ("manual", None, None, False)
    assert rules.is_locked(d)


def test_add_bumps_meeting_updated_at(env):
    seed()
    sql("UPDATE meetings SET updated_at='2000-01-01T00:00:00+00:00' WHERE id='m1'")
    editing.add_decision("m1", content="x")
    assert db.get_meeting("m1")["updated_at"] > "2000-01-01T00:00:00+00:00"


# ---------- 待辦：修改（驗收 1） ----------

def test_content_edit_locks_but_toggle_does_not(env):
    seed()
    a1, a2 = action_ids()
    done = editing.update_item("action", "m1", a1, planner("action", is_done=True))
    assert done["is_done"] is True and done["edited_by_user"] is False and not rules.is_locked(done)
    edited = editing.update_item("action", "m1", a2, planner("action", task="改過的待辦", owner="小華"))
    assert (edited["task"], edited["owner"], edited["edited_by_user"]) == ("改過的待辦", "小華", True)
    assert rules.is_locked(edited)
    stored = {a["id"]: a for a in db.get_result("m1")["action_items"]}
    assert stored[a1]["edited_by_user"] is False and stored[a2]["edited_by_user"] is True


def test_unchanged_value_does_not_lock(env):
    seed()
    a1, _ = action_ids()
    item = editing.update_item("action", "m1", a1, planner("action", task="原待辦一", owner="小明"))
    assert item["edited_by_user"] is False


def test_is_new_cleared_by_edit_toggle_and_confirm(env):
    """驗收 4：is_new 在編輯、勾選、確認後消失（is_new 由 M05 設定，這裡直接寫入模擬）。"""
    seed()
    ids = action_ids()
    sql("UPDATE action_items SET is_new=1")
    a = editing.update_item("action", "m1", ids[0], planner("action", task="改"))
    b = editing.update_item("action", "m1", ids[1], planner("action", is_done=True))
    assert (a["is_new"], a["edited_by_user"]) == (False, True) and (b["is_new"], b["edited_by_user"]) == (False, False)
    sql("UPDATE action_items SET is_new=1 WHERE id=?", (ids[0],))
    c = editing.update_item("action", "m1", ids[0], planner("action", is_new=False))
    assert c["is_new"] is False and c["task"] == "改"


def test_confirm_does_not_lock(env):
    seed()
    a1, _ = action_ids()
    sql("UPDATE action_items SET is_new=1")
    c = editing.update_item("action", "m1", a1, planner("action", is_new=False))
    assert (c["is_new"], c["edited_by_user"]) == (False, False)


def test_update_clears_due_and_due_date_with_null(env):
    seed()
    a1, _ = action_ids()
    editing.update_item("action", "m1", a1, planner("action", due_date="2026-12-01"))
    cleared = editing.update_item("action", "m1", a1, planner("action", due=None, due_date=None))
    assert (cleared["due"], cleared["due_date"]) == (None, None)


def test_editing_manual_item_keeps_origin(env):
    seed()
    m = editing.add_action("m1", task="手動", owner="未指定", due=None, due_date=None)
    out = editing.update_item("action", "m1", m["id"], planner("action", task="手動改"))
    assert out["origin"] == "manual" and out["task"] == "手動改"


def test_update_decision_locks_on_content_change(env):
    seed()
    d = db.get_result("m1")["decisions"][0]
    out = editing.update_item("decision", "m1", d["id"], planner("decision", content="改決議"))
    assert (out["content"], out["edited_by_user"]) == ("改決議", True)
    assert out["source_idx"] == 3 and out["source_sec"] == 20.0     # 內容改了，來源仍在


def test_planner_none_returns_current_without_writing(env):
    seed()
    a1, _ = action_ids()
    sql("UPDATE meetings SET updated_at='2000-01-01T00:00:00+00:00' WHERE id='m1'")
    out = editing.update_item("action", "m1", a1, lambda cur: None)
    assert out["id"] == a1 and db.get_meeting("m1")["updated_at"] == "2000-01-01T00:00:00+00:00"


def test_unlisted_column_is_refused_and_rolled_back(env):
    """防呆：planner 若回傳未列管的欄位（例如想改 meeting_id、origin），整筆失敗、不寫入。"""
    seed()
    a1, _ = action_ids()
    for bad in ({"origin": "manual"}, {"meeting_id": "other"}, {"id": 99}, {"source_sec": 1.0}):
        with pytest.raises(ValueError):
            editing.update_item("action", "m1", a1, lambda cur, b=bad: b)
    assert db.get_result("m1")["action_items"][0]["origin"] == "ai"


# ---------- 刪除 ----------

def test_delete_removes_item_including_locked(env):
    seed()
    a1, a2 = action_ids()
    editing.update_item("action", "m1", a1, planner("action", task="鎖定的"))
    editing.delete_item("action", "m1", a1)                          # 鎖定項也能刪
    assert action_ids() == [a2]
    editing.delete_item("decision", "m1", db.get_result("m1")["decisions"][0]["id"])
    assert db.get_result("m1")["decisions"] == []


def test_delete_twice_is_not_found(env):
    seed()
    a1, _ = action_ids()
    editing.delete_item("action", "m1", a1)
    with pytest.raises(editing.NotFound):
        editing.delete_item("action", "m1", a1)


def test_ids_are_never_reused_after_delete(env):
    """AUTOINCREMENT：刪掉最後一筆再新增，不會拿到舊 id（否則過期的畫面會改到別人的項目）。"""
    seed()
    last = action_ids()[-1]
    editing.delete_item("action", "m1", last)
    assert editing.add_action("m1", task="新", owner="未指定", due=None, due_date=None)["id"] > last


# ---------- 別場會議的 id（驗收 2） ----------

def test_item_of_another_meeting_is_not_found_and_untouched(env):
    seed("a")
    seed("b")
    a_item = action_ids("a")[0]
    a_dec = db.get_result("a")["decisions"][0]["id"]
    with pytest.raises(editing.NotFound):
        editing.update_item("action", "b", a_item, planner("action", task="入侵"))
    with pytest.raises(editing.NotFound):
        editing.delete_item("action", "b", a_item)
    with pytest.raises(editing.NotFound):
        editing.update_item("decision", "b", a_dec, planner("decision", content="入侵"))
    with pytest.raises(editing.NotFound):
        editing.delete_item("decision", "b", a_dec)
    assert db.get_result("a")["action_items"][0]["task"] == "原待辦一" and len(db.get_result("a")["decisions"]) == 1


def test_ids_are_not_interchangeable_between_action_and_decision_tables(env):
    seed()
    with pytest.raises(editing.NotFound):
        editing.update_item("action", "m1", 9999, planner("action", task="x"))


# ---------- 狀態守門（驗收 2、K7）：在交易內重新判斷 ----------

ALL_WRITES = {
    "summary": lambda mid: editing.update_summary(mid, "x", None),
    "add_action": lambda mid: editing.add_action(mid, task="x", owner="未指定", due=None, due_date=None),
    "add_decision": lambda mid: editing.add_decision(mid, content="x"),
    "update_action": lambda mid: editing.update_item("action", mid, 1, planner("action", task="x")),
    "update_decision": lambda mid: editing.update_item("decision", mid, 1, planner("decision", content="x")),
    "delete_action": lambda mid: editing.delete_item("action", mid, 1),
    "delete_decision": lambda mid: editing.delete_item("decision", mid, 1),
}


@pytest.mark.parametrize("status", ["queued", "transcribing", "summarizing", "transcribed", "failed"])
@pytest.mark.parametrize("op", list(ALL_WRITES))
def test_every_write_refused_unless_done_and_changes_nothing(env, status, op):
    seed(status=status)
    snapshot = db.get_result("m1")
    with pytest.raises(editing.NotEditable) as e:
        ALL_WRITES[op]("m1")
    assert e.value.status == status
    assert db.get_result("m1") == snapshot


@pytest.mark.parametrize("op", list(ALL_WRITES))
def test_every_write_on_missing_meeting_is_not_editable_none(env, op):
    with pytest.raises(editing.NotEditable) as e:
        ALL_WRITES[op]("nope")
    assert e.value.status is None


def test_status_flip_after_route_check_is_caught_inside_transaction(env):
    """TOCTOU：路由層看到 done，之後（M05 重新生成）才把狀態切到 summarizing；寫入端必須自己再判斷一次。"""
    seed()
    assert db.get_meeting("m1")["status"] == "done"       # ← 路由層的 require_meeting 看到的
    db.set_status("m1", "summarizing")                    # ← 其後狀態改變
    with pytest.raises(editing.NotEditable):
        editing.add_action("m1", task="x", owner="未指定", due=None, due_date=None)
    assert len(db.get_result("m1")["action_items"]) == 2


def test_failed_write_leaves_no_partial_state(env):
    """交易失敗（BadSource）之後，連線釋放、資料庫沒有殘留鎖：下一次寫入正常。"""
    seed()
    with pytest.raises(editing.BadSource):
        editing.update_summary("m1", "x", [{"text": "a", "source_idx": 50}])
    assert editing.add_decision("m1", content="之後仍可寫入")["origin"] == "manual"


# ---------- 併發 ----------

def test_concurrent_adds_all_land_with_distinct_ids(env):
    seed()
    errors, ids = [], []

    def worker(i):
        try:
            ids.append(editing.add_action("m1", task=f"併發 {i}", owner="未指定", due=None, due_date=None)["id"])
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and len(set(ids)) == 12 and len(action_ids()) == 14


def test_concurrent_toggle_and_edit_do_not_lose_updates(env):
    """同一項目同時「勾選」與「改文字」：兩個欄位都要保留（讀判斷寫在同一個交易內）。"""
    seed()
    a1, _ = action_ids()
    t1 = threading.Thread(target=lambda: editing.update_item("action", "m1", a1, planner("action", is_done=True)))
    t2 = threading.Thread(target=lambda: editing.update_item("action", "m1", a1, planner("action", task="同時改")))
    t1.start(); t2.start(); t1.join(); t2.join()
    item = db.get_result("m1")["action_items"][0]
    assert item["is_done"] is True and item["task"] == "同時改" and item["edited_by_user"] is True


# ---------- 匯出與列表看得到編輯結果 ----------

def test_markdown_export_reflects_edits(env):
    from app.services import export
    seed()
    editing.update_summary("m1", "人工概要", [{"text": "人工重點", "source_idx": 1}])
    editing.add_action("m1", task=rules.task("手動 | 待辦\n## 偷渡標題"), owner="小華", due="明天", due_date=None)
    editing.add_decision("m1", content="手動決議")
    md = export.build_markdown(db.get_meeting("m1"), db.get_result("m1"))
    assert "人工概要" in md and "人工重點（00:05）" in md and "手動決議（來源未確認）" in md
    assert "手動 \\| 待辦 ## 偷渡標題" in md and "\n## 偷渡標題" not in md     # 經規則層清理：單行、| 跳脫，不會產生標題


def test_list_counts_follow_add_and_delete(env):
    seed()
    editing.add_action("m1", task="x", owner="未指定", due=None, due_date=None)
    total = lambda: db.list_meetings(limit=10, offset=0, status=None, owner_id=None)[0][0]["action_total"]  # noqa: E731
    assert total() == 3
    editing.delete_item("action", "m1", action_ids()[0])
    assert total() == 2


def test_deleting_meeting_cascades_to_items(env):
    seed()
    editing.add_action("m1", task="x", owner="未指定", due=None, due_date=None)
    db.delete_meeting("m1")
    assert sql("SELECT COUNT(*) AS n FROM action_items")[0]["n"] == 0
