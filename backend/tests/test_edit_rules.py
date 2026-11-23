"""M04 services/edit_rules.py：欄位驗證、文字清理、鎖定規則（純函式，不需要 FastAPI、pydantic、資料庫）。

對應規格書 §5.6 的「驗證」與驗收 1（鎖定規則）；K4 鎖定語意、K5 來源參照、K6 重點形狀。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import edit_rules as r  # noqa: E402


def err(fn, *args):
    """呼叫並回傳 EditError（沒丟出就讓測試失敗）。"""
    with pytest.raises(r.EditError) as e:
        fn(*args)
    return e.value


def is_422(e: r.EditError) -> bool:
    return (e.code, e.status) == ("VALIDATION_ERROR", 422)


# ---------- 文字清理 ----------

@pytest.mark.parametrize("raw,expected", [
    ("  前後空白  ", "前後空白"),
    ("第一行\n第二行", "第一行 第二行"),
    ("第一行\r\n\r\n  第二行", "第一行 第二行"),
    ("A\u2028B\u2029C", "A B C"),
    ("Tab\t分隔", "Tab 分隔"),
    ("含\x00空字元\x07與\x1b控制", "含空字元與控制"),
    ("## 標題\n- 清單", "## 標題 - 清單"),          # 換行被壓成空白，不會變成 Markdown 結構
])
def test_single_line(raw, expected):
    assert r.single_line(raw) == expected


def test_multi_line_keeps_paragraphs_and_unifies_newlines():
    assert r.multi_line("  第一段\r\n\r\n第二段\r第三段\u2028  ") == "第一段\n\n第二段\n第三段"
    assert r.multi_line("a\x00b") == "ab"


# ---------- 必填文字：長度（以 Unicode 碼位計算） ----------

@pytest.mark.parametrize("fn,limit", [(r.task, 500), (r.content, 500), (r.overview, 2000)])
def test_required_text_bounds(fn, limit):
    assert fn("好" * limit) == "好" * limit                 # 剛好等於上限
    assert is_422(err(fn, "好" * (limit + 1)))             # 多一個字
    assert is_422(err(fn, ""))
    assert is_422(err(fn, "   \n\t  "))                    # 只有空白
    assert is_422(err(fn, None))
    assert is_422(err(fn, 123))
    assert is_422(err(fn, ["a"]))


def test_length_counts_code_points_not_utf16_units():
    """前端以 [...s].length 計算；Python len() 也是碼位。500 個 emoji 在 JS 的 .length 是 1000，但仍合法。"""
    assert r.task("😀" * 500) == "😀" * 500
    assert is_422(err(r.task, "😀" * 501))


def test_whitespace_is_trimmed_before_length_check():
    assert r.task(" " * 10 + "好" * 500 + " " * 10) == "好" * 500


def test_overview_allows_paragraphs_but_task_does_not():
    assert r.overview("第一段\n\n第二段") == "第一段\n\n第二段"
    assert r.task("第一段\n\n第二段") == "第一段 第二段"


# ---------- owner、due、due_date ----------

@pytest.mark.parametrize("value", [None, "", "   ", "\n"])
def test_owner_blank_becomes_unassigned(value):
    assert r.owner(value) == "未指定"


def test_owner_rules():
    assert r.owner("  小明 ") == "小明"
    assert r.owner("名" * 50) == "名" * 50
    assert is_422(err(r.owner, "名" * 51))
    assert is_422(err(r.owner, 5))
    assert is_422(err(r.owner, ["小明"]))


@pytest.mark.parametrize("value", [None, "", "  "])
def test_due_blank_is_none(value):
    assert r.due(value) is None


def test_due_rules():
    assert r.due(" 下週五 ") == "下週五"
    assert r.due("期" * 50) == "期" * 50
    assert is_422(err(r.due, "期" * 51))
    assert is_422(err(r.due, 20261122))


@pytest.mark.parametrize("value", ["2026-11-22", "2028-02-29", "0001-01-01", "9999-12-31", " 2026-11-22 "])
def test_due_date_valid(value):
    assert r.due_date(value) == value.strip()


@pytest.mark.parametrize("value", [
    "2026/11/22", "2026-1-1", "26-11-22", "2026-13-01", "2026-00-10", "2026-02-30", "2026-02-29",
    "2026-11-22T00:00", "", "   ", "下週五", "２０２６-１１-２２", "2026-11-22x",
])
def test_due_date_invalid(value):
    assert is_422(err(r.due_date, value))


@pytest.mark.parametrize("value", [20261122, 1.5, True, ["2026-11-22"], {"d": 1}])
def test_due_date_wrong_type(value):
    assert is_422(err(r.due_date, value))


def test_due_date_null_is_allowed():
    assert r.due_date(None) is None


# ---------- 重點（K5、K6） ----------

def test_key_points_count_bounds():
    one = [{"text": "a"}]
    assert r.key_points(one) == [{"text": "a", "source_idx": None}]
    assert len(r.key_points([{"text": str(i)} for i in range(7)])) == 7
    assert is_422(err(r.key_points, []))
    assert is_422(err(r.key_points, [{"text": str(i)} for i in range(8)]))
    assert is_422(err(r.key_points, None))
    assert is_422(err(r.key_points, "重點"))
    assert is_422(err(r.key_points, {"text": "a"}))


def test_key_points_item_shape():
    assert r.key_points([{"text": " 重點\n一 ", "source_idx": 3}]) == [{"text": "重點 一", "source_idx": 3}]
    assert is_422(err(r.key_points, ["純字串"]))                       # K6：物件形狀
    assert is_422(err(r.key_points, [{"text": ""}]))
    assert is_422(err(r.key_points, [{"text": None}]))
    assert is_422(err(r.key_points, [{"source_idx": 1}]))             # 缺 text
    assert is_422(err(r.key_points, [{"text": "a", "origin": "ai"}]))   # 未知欄位
    assert is_422(err(r.key_points, [{"text": "好" * 501}]))
    assert r.key_points([{"text": "好" * 500}])[0]["text"] == "好" * 500


@pytest.mark.parametrize("bad", [-1, "3", 1.5, True, False, [1]])
def test_key_point_source_idx_must_be_non_negative_int(bad):
    assert is_422(err(r.key_points, [{"text": "a", "source_idx": bad}]))


def test_key_point_source_sec_is_ignored_not_trusted():
    """K5：source_sec 一律由伺服器依句子 start_sec 回填；呼叫端給的值不採信（也不報錯）。"""
    out = r.key_points([{"text": "a", "source_idx": 1, "source_sec": 99999.0}])
    assert out == [{"text": "a", "source_idx": 1}]


# ---------- PATCH /summary ----------

def test_parse_summary_patch_accepts_either_or_both():
    assert r.parse_summary_patch({"overview": " 新概要 "}) == {"overview": "新概要"}
    assert r.parse_summary_patch({"key_points": [{"text": "a"}]}) == {"key_points": [{"text": "a", "source_idx": None}]}
    both = r.parse_summary_patch({"overview": "o", "key_points": [{"text": "a", "source_idx": 0}]})
    assert set(both) == {"overview", "key_points"}


@pytest.mark.parametrize("body", [{}, {"overview": None}, {"overview": ""}, {"overview": 3},
                                  {"key_points": None}, {"key_points": []}, {"open_questions": []},
                                  {"edited_by_user": False}, {"overview": "o", "extra": 1}])
def test_parse_summary_patch_rejects(body):
    assert is_422(err(r.parse_summary_patch, body))


@pytest.mark.parametrize("body", [None, [], "x", 3, [{"overview": "o"}]])
def test_body_must_be_a_json_object(body):
    e = err(r.parse_summary_patch, body)
    assert is_422(e) and "JSON 物件" in e.message
    assert is_422(err(r.parse_item_create, "action", body))
    assert is_422(err(r.parse_item_patch, "decision", body))


# ---------- POST ----------

def test_parse_action_create_defaults():
    assert r.parse_item_create("action", {"task": " 補測試 "}) == {
        "task": "補測試", "owner": "未指定", "due": None, "due_date": None}
    full = r.parse_item_create("action", {"task": "t", "owner": "小華", "due": "下週五", "due_date": "2026-11-27"})
    assert full == {"task": "t", "owner": "小華", "due": "下週五", "due_date": "2026-11-27"}


def test_parse_decision_create():
    assert r.parse_item_create("decision", {"content": " 採用方案 A "}) == {"content": "採用方案 A"}


@pytest.mark.parametrize("kind,body", [
    ("action", {}), ("action", {"owner": "小明"}), ("action", {"task": ""}), ("action", {"task": None}),
    ("action", {"task": "t", "owner": 5}), ("action", {"task": "t", "due_date": "明天"}),
    ("action", {"task": "t", "is_done": True}),              # 新增時不能直接設完成
    ("action", {"task": "t", "origin": "ai"}),               # 內部欄位不能由呼叫端寫入
    ("action", {"task": "t", "edited_by_user": False}),
    ("action", {"task": "t", "is_new": True}),
    ("action", {"task": "t", "source_idx": 1}),              # 手動項目沒有來源（K5）
    ("decision", {}), ("decision", {"content": ""}), ("decision", {"task": "t"}),
    ("decision", {"content": "c", "origin": "ai"}),
])
def test_parse_create_rejects(kind, body):
    assert is_422(err(r.parse_item_create, kind, body))


# ---------- PATCH 待辦／決議 ----------

def test_parse_action_patch_only_returns_sent_fields():
    assert r.parse_item_patch("action", {"task": " 新 "}) == {"task": "新"}
    assert r.parse_item_patch("action", {"is_done": True}) == {"is_done": True}
    assert r.parse_item_patch("action", {"owner": None, "due": None, "due_date": None}) == {
        "owner": "未指定", "due": None, "due_date": None}
    assert r.parse_item_patch("action", {"is_new": False}) == {"is_new": False}


@pytest.mark.parametrize("body", [
    {}, {"task": None}, {"task": ""}, {"is_done": None}, {"is_done": 1}, {"is_done": "true"}, {"is_done": 0},
    {"is_new": True}, {"is_new": None}, {"is_new": 0}, {"is_new": "false"},
    {"origin": "manual"}, {"edited_by_user": False}, {"id": 5}, {"source_idx": 1}, {"source_sec": 3.0},
    {"due_date": "2026-02-30"}, {"owner": ["a"]},
])
def test_parse_action_patch_rejects(body):
    assert is_422(err(r.parse_item_patch, "action", body))


def test_decision_patch_has_no_is_done_and_no_task():
    assert r.parse_item_patch("decision", {"content": " 新決議 "}) == {"content": "新決議"}
    assert r.parse_item_patch("decision", {"is_new": False}) == {"is_new": False}
    for body in ({"is_done": True}, {"task": "t"}, {"owner": "a"}, {"content": None}, {"content": ""}, {}):
        assert is_422(err(r.parse_item_patch, "decision", body))


# ---------- 鎖定規則：plan_update（K4） ----------

def action(**over):
    base = {"id": 1, "owner": "小明", "task": "補測試", "due": "下週五", "due_date": None,
            "is_done": False, "edited_by_user": False, "is_new": False, "origin": "ai"}
    return base | over


def decision(**over):
    return {"id": 1, "content": "採用 A", "edited_by_user": False, "is_new": False, "origin": "ai"} | over


@pytest.mark.parametrize("field,value", [
    ("task", "改過的事項"), ("owner", "小華"), ("due", "明天"), ("due_date", "2026-12-01"), ("due", None),
])
def test_content_change_locks(field, value):
    sets = r.plan_update("action", action(), {field: value})
    assert sets == {field: value, "edited_by_user": True}


def test_decision_content_change_locks():
    assert r.plan_update("decision", decision(), {"content": "改採 B"}) == {"content": "改採 B", "edited_by_user": True}


def test_toggling_done_does_not_lock():
    """驗收 1：只勾選完成 → 不鎖定。"""
    assert r.plan_update("action", action(), {"is_done": True}) == {"is_done": True}
    assert r.plan_update("action", action(is_done=True), {"is_done": False}) == {"is_done": False}


def test_confirming_new_does_not_lock():
    assert r.plan_update("action", action(is_new=True), {"is_new": False}) == {"is_new": False}
    assert r.plan_update("decision", decision(is_new=True), {"is_new": False}) == {"is_new": False}


def test_any_actual_change_clears_is_new():
    assert r.plan_update("action", action(is_new=True), {"is_done": True}) == {"is_done": True, "is_new": False}
    assert r.plan_update("action", action(is_new=True), {"task": "改"}) == {
        "task": "改", "is_new": False, "edited_by_user": True}


def test_no_actual_difference_means_no_write_and_no_lock():
    """值沒變就不是修改：送出相同的值、或前端勾選時把整列一起送出，都不會誤鎖。"""
    assert r.plan_update("action", action(), {"task": "補測試"}) is None
    assert r.plan_update("action", action(), {"task": "補測試", "owner": "小明", "due": "下週五", "is_done": False}) is None
    assert r.plan_update("action", action(is_new=True), {"task": "補測試"}) is None       # 沒變，is_new 也不動
    assert r.plan_update("action", action(), {"is_new": False}) is None                  # 本來就不是新的
    assert r.plan_update("decision", decision(), {"content": "採用 A"}) is None


def test_whole_row_toggle_only_flips_done():
    sets = r.plan_update("action", action(), {"task": "補測試", "owner": "小明", "due": "下週五", "is_done": True})
    assert sets == {"is_done": True}


def test_mixed_change_locks_and_includes_both():
    sets = r.plan_update("action", action(), {"task": "改", "is_done": True})
    assert sets == {"task": "改", "is_done": True, "edited_by_user": True}


def test_editing_manual_item_keeps_it_locked_by_origin():
    sets = r.plan_update("action", action(origin="manual"), {"task": "改"})
    assert sets == {"task": "改", "edited_by_user": True}


def test_is_locked_k4():
    assert not r.is_locked(action())
    assert r.is_locked(action(edited_by_user=True))
    assert r.is_locked(action(origin="manual"))
    assert not r.is_locked(action(is_done=True, is_new=True))        # 勾選、新項目都不算鎖定
    assert r.is_locked(decision(origin="manual"))


# ---------- 與其他模組的一致性、日誌衛生 ----------

def test_unassigned_matches_schema_constant():
    schemas = pytest.importorskip("pydantic") and __import__("app.schemas", fromlist=["UNASSIGNED"])
    assert r.UNASSIGNED == schemas.UNASSIGNED


def test_error_messages_never_echo_user_content():
    """H-7：錯誤訊息只含欄位名稱與原因，不回顯使用者輸入的內容（可能是會議機密）。"""
    secret = "機密內容-SECRET-9527"
    errors = [
        err(r.task, secret * 100), err(r.due_date, secret), err(r.owner, [secret]),
        err(r.key_points, [{"text": secret, "source_idx": "x"}]),
        err(r.parse_item_patch, "action", {"is_done": secret}),
        err(r.parse_summary_patch, {"overview": ["機密"], secret: 1}),
    ]
    for e in errors:
        assert "SECRET" not in e.message and "機密內容" not in e.message, e.message
    assert all(e.message.startswith(("欄位 ", "請求")) or "沒有要修改" in e.message for e in errors)


def test_unknown_field_message_lists_allowed_fields_only():
    e = err(r.parse_item_patch, "action", {"x" * 500: 1})
    assert len(e.message) < 100 and "xxx" not in e.message and "is_done" in e.message
