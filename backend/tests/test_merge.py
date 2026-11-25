"""M05 合併規則的單元測試（規格書 §5.7 驗收 7）：純函式，不需要資料庫、FastAPI 或 Gemini。

涵蓋：鎖定（K4）、重複、更新、新增、刪除、已完成保留、門檻邊界（剛好等於）、來源相差 2 與 3、來源為空、
一對一貪婪、確定性、分割性質（每個舊 id、新序號恰好出現一次）。
"""
import random

import pytest

from app.services import merge
from app.services.merge import MergePlan, is_locked, plan_merge
from app.services.similarity import similar


def old_item(id, task, idx=None, **kw):
    return {"id": id, "task": task, "source_idx": idx, "edited_by_user": False, "origin": "ai",
            "is_done": False, **kw}


def new_item(task, idx=None):
    return {"task": task, "source_idx": idx}


def plan(old, new, **kw):
    return plan_merge(old, new, text_key="task", **kw)


# ---------- K4 鎖定語意 ----------

@pytest.mark.parametrize("item,expected", [
    ({"edited_by_user": True, "origin": "ai"}, True),
    ({"edited_by_user": False, "origin": "manual"}, True),
    ({"edited_by_user": True, "origin": "manual"}, True),
    ({"edited_by_user": False, "origin": "ai"}, False),
    ({}, False),                                                   # 欄位缺漏視為未鎖定
    ({"edited_by_user": 1}, True),                                 # 資料庫的整數形式
    ({"edited_by_user": 0, "origin": "ai", "is_done": True, "is_new": True}, False),   # 勾選、新項目都不算內容修改
])
def test_is_locked(item, expected):
    assert is_locked(item) is expected


# ---------- 基本分類 ----------

def test_unmatched_new_is_inserted_and_old_unlocked_is_deleted():
    p = plan([old_item(1, "完全不相干的舊待辦事項", 0)], [new_item("zzzz qqqq wwww", 50)])
    assert p == MergePlan(keep=(), update=(), insert=(0,), duplicates=(), delete=(1,))


def test_locked_item_is_always_kept_even_without_match():
    p = plan([old_item(1, "人工改過的待辦", 0, edited_by_user=True), old_item(2, "手動新增", None, origin="manual")], [])
    assert p.keep == (1, 2) and p.delete == () and p.update == () and p.insert == ()


def test_new_item_duplicating_locked_item_is_discarded():
    """驗收 2：與鎖定項重複的新待辦不出現第二份。"""
    p = plan([old_item(1, "補齊測試資料", 2, edited_by_user=True)], [new_item("補齊測試資料", 2)])
    assert p.duplicates == ((0, 1),) and p.insert == () and p.update == () and p.keep == (1,)


def test_new_item_matching_unlocked_old_updates_in_place():
    p = plan([old_item(7, "補齊測試資料", 2)], [new_item("補齊測試資料。", 3)])
    assert p.update == ((7, 0),) and p.insert == () and p.delete == () and p.keep == ()


def test_done_unmatched_unlocked_old_is_kept_not_deleted():
    p = plan([old_item(1, "已經做完的舊事項", 0, is_done=True), old_item(2, "沒做完的舊事項", 0)], [])
    assert p.keep == (1,) and p.delete == (2,)


def test_done_old_matching_new_is_updated_not_kept_twice():
    p = plan([old_item(1, "補齊測試資料", 2, is_done=True)], [new_item("補齊測試資料", 2)])
    assert p.update == ((1, 0),) and p.keep == () and p.delete == ()


def test_empty_inputs():
    assert plan([], []) == MergePlan((), (), (), (), ())
    assert plan([], [new_item("a"), new_item("b")]).insert == (0, 1)


def test_decisions_use_their_own_text_key():
    p = plan_merge([{"id": 5, "content": "簡報用學校範本", "source_idx": 3, "edited_by_user": True, "origin": "ai"}],
                   [{"content": "簡報用學校範本", "source_idx": 3}], text_key="content")
    assert p.duplicates == ((0, 5),) and p.keep == (5,)


# ---------- 門檻邊界 ----------

# 正規化後各 5 字、共同前綴 3 字 → SequenceMatcher ratio = 2*3/10 = 0.6（浮點數與字面值 0.6 完全相同）
A, B = "abcxy", "abcpq"


def test_fixture_strings_have_the_ratio_the_boundary_tests_assume():
    assert similar(A, B) == 0.6


def test_exactly_equal_to_threshold_matches():
    p = plan([old_item(1, A, 0)], [new_item(B, 0)], threshold=0.6)
    assert p.update == ((1, 0),)


def test_just_above_threshold_does_not_match():
    p = plan([old_item(1, A, 0)], [new_item(B, 0)], threshold=0.6000001)
    assert p.update == () and p.insert == (0,) and p.delete == (1,)


def test_default_threshold_is_the_specified_initial_value():
    assert merge.DEFAULT_THRESHOLD == 0.6 and merge.MAX_SOURCE_GAP == 2


# ---------- 來源相近條件 ----------

@pytest.mark.parametrize("old_idx,new_idx,matches", [
    (10, 10, True), (10, 12, True), (12, 10, True),      # 相差 0、2：相近
    (10, 13, False), (13, 10, False),                    # 相差 3：不相近（即使文字完全相同）
    (None, 99, True), (99, None, True), (None, None, True),   # 任一方為空：略過來源條件
])
def test_source_gap_boundaries(old_idx, new_idx, matches):
    p = plan([old_item(1, "補齊測試資料", old_idx)], [new_item("補齊測試資料", new_idx)])
    assert bool(p.update) is matches
    assert bool(p.insert) is (not matches)


# ---------- 一對一貪婪與確定性 ----------

def table_similar(table):
    return lambda a, b: table.get((a, b), 0.0)


def test_one_to_one_second_new_item_is_inserted_not_double_matched():
    """兩個新項目都像同一個舊項目：只有一個配到，另一個新增（不會兩個都沿用同一個 id）。"""
    p = plan([old_item(1, "補齊測試資料", 2)], [new_item("補齊測試資料", 2), new_item("補齊測試資料", 2)])
    assert p.update == ((1, 0),) and p.insert == (1,)


def test_highest_similarity_pair_wins_first():
    sim = table_similar({("N0", "O1"): 0.9, ("N0", "O2"): 0.65, ("N1", "O1"): 0.7})
    p = plan([old_item(1, "O1"), old_item(2, "O2")], [new_item("N0"), new_item("N1")], similar=sim)
    # N0–O1 (0.9) 先取；N1 只剩 O1（已被取走）→ 新增；O2 未配到 → 刪除
    assert p.update == ((1, 0),) and p.insert == (1,) and p.delete == (2,)


def test_tie_breaks_by_new_order_then_old_order():
    sim = lambda a, b: 0.8
    p = plan([old_item(1, "O1"), old_item(2, "O2")], [new_item("N0"), new_item("N1")], similar=sim)
    assert p.update == ((1, 0), (2, 1))                  # 全部同分：新 0 配舊 1（順序在前），新 1 配舊 2


def test_locked_and_unlocked_compete_by_similarity():
    sim = table_similar({("N0", "L"): 0.7, ("N0", "U"): 0.9})
    p = plan([old_item(1, "L", edited_by_user=True), old_item(2, "U")], [new_item("N0")], similar=sim)
    assert p.update == ((2, 0),) and p.duplicates == () and p.keep == (1,)


def test_same_input_same_output_repeatedly():
    old = [old_item(i, f"待辦事項第{i}項內容", i) for i in range(8)]
    new = [new_item(f"待辦事項第{i}項內容", i) for i in (3, 1, 2, 7, 0)] + [new_item("全新的事項", 30)]
    first = plan(old, new)
    assert all(plan(old, new) == first for _ in range(20))


# ---------- 性質：分割 ----------

def _random_case(rng):
    words = ["補齊", "測試", "資料", "部署", "簡報", "範本", "文件", "審查", "上線", "報告"]
    mk = lambda: "".join(rng.choice(words) for _ in range(rng.randint(1, 3)))
    old = [old_item(i + 1, mk(), rng.choice([None, rng.randint(0, 12)]),
                    edited_by_user=rng.random() < 0.3, origin=rng.choice(["ai", "ai", "manual"]),
                    is_done=rng.random() < 0.3) for i in range(rng.randint(0, 8))]
    new = [new_item(mk(), rng.choice([None, rng.randint(0, 12)])) for _ in range(rng.randint(0, 8))]
    return old, new


def test_every_old_id_and_new_index_lands_in_exactly_one_bucket():
    rng = random.Random(20261124)
    for _ in range(300):
        old, new = _random_case(rng)
        p = plan(old, new)
        old_ids = list(p.keep) + [o for o, _ in p.update] + list(p.delete)
        assert sorted(old_ids) == sorted(o["id"] for o in old)
        new_idx = [n for _, n in p.update] + list(p.insert) + [n for n, _ in p.duplicates]
        assert sorted(new_idx) == list(range(len(new)))
        assert plan(old, new) == p                       # 確定性
        locked = {o["id"] for o in old if is_locked(o)}
        assert locked <= set(p.keep)                     # 鎖定項一律保留
        assert not locked & set(p.delete)
        assert not locked & {o for o, _ in p.update}     # 鎖定項不被更新
        done = {o["id"] for o in old if o["is_done"]}
        assert not done & set(p.delete)                  # 已完成項不被刪除
