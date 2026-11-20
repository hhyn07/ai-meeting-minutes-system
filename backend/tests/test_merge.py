"""M05 合併規則（規格書 v1.1 §5.7 驗收 1、2、3、7）。純函式測試，不需要資料庫。"""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import merge  # noqa: E402
from app.services.similarity import similar  # noqa: E402


def old(id, task, src, **kw):
    return {"id": id, "task": task, "owner": "小明", "source_idx": src, "is_done": 0,
            "is_new": 0, "edited_by_user": 0, "origin": "ai", **kw}


def new(task, src, owner="小明"):
    return {"task": task, "owner": owner, "source_idx": src, "due": None}


# ---------- 驗收 1：人工修改、手動新增、已完成都保留 ----------

def test_acceptance_1_edited_manual_and_done_survive():
    olds = [old(1, "人工改過的待辦", 3, edited_by_user=1),
            old(2, "手動加的待辦", None, origin="manual"),
            old(3, "已經做完的待辦", 8, is_done=1),
            old(4, "沒人碰過的舊待辦", 12)]
    plan = merge.plan_merge(olds, [new("全新的事項", 20)], "task")
    assert plan.keep == [1, 2, 3]           # 鎖定兩項＋已完成一項，內容不動
    assert plan.delete == [4]               # 沒對應的未鎖定、未完成 → 刪除
    assert plan.update == []


# ---------- 驗收 2：與鎖定項重複的新項目不出現第二份 ----------

def test_acceptance_2_duplicate_of_locked_is_dropped():
    olds = [old(1, "小明下週五交期末報告", 5, edited_by_user=1)]
    plan = merge.plan_merge(olds, [new("小明下週五前交期末報告", 6)], "task")
    assert plan.insert == [] and len(plan.dropped) == 1 and plan.keep == [1]


# ---------- 驗收 3：新增項目帶 is_new=1 ----------

def test_acceptance_3_new_items_marked_is_new():
    plan = merge.plan_merge([], [new("甲事項", 1), new("乙事項", 2)], "task")
    assert [i["is_new"] for i in plan.insert] == [1, 1] and all("id" not in i for i in plan.insert)


# ---------- 規則 3：對應到未鎖定舊項目 → 沿用 id、is_done、is_new，內容更新 ----------

def test_matched_unlocked_reuses_id_and_is_done_updates_content():
    olds = [old(7, "整理會議紀錄", 4, is_done=1, is_new=1)]
    plan = merge.plan_merge(olds, [new("整理會議記錄", 5, owner="小華")], "task")
    assert plan.update == [(7, {"task": "整理會議記錄", "owner": "小華", "source_idx": 5, "due": None})]
    assert plan.keep == [] and plan.delete == [] and plan.insert == []   # is_done 與 is_new 不在更新欄位內＝沿用


# ---------- 驗收 7：門檻與來源邊界 ----------

def test_threshold_exactly_equal_matches_and_just_above_does_not():
    a, b = "甲乙丙丁戊", "甲乙丙丁己"
    score = similar(a, b)
    assert merge.plan_merge([old(1, a, 1)], [new(b, 1)], "task", threshold=score).update
    assert not merge.plan_merge([old(1, a, 1)], [new(b, 1)], "task", threshold=score + 0.01).update


@pytest.mark.parametrize("gap,matched", [(2, True), (3, False)])
def test_source_gap_boundary(gap, matched):
    plan = merge.plan_merge([old(1, "準備簡報", 10)], [new("準備簡報", 10 + gap)], "task")
    assert bool(plan.update) is matched


@pytest.mark.parametrize("old_src,new_src", [(None, 50), (50, None), (None, None)])
def test_missing_source_skips_gap_condition(old_src, new_src):
    assert merge.plan_merge([old(1, "準備簡報", old_src)], [new("準備簡報", new_src)], "task").update


# ---------- 一對一、確定性 ----------

def test_one_to_one_two_new_items_cannot_both_match_one_locked():
    plan = merge.plan_merge([old(1, "準備簡報", 5, edited_by_user=1)],
                            [new("準備簡報", 5), new("準備簡報。", 6)], "task")
    assert len(plan.dropped) == 1 and len(plan.insert) == 1


def test_greedy_prefers_highest_score():
    olds = [old(1, "準備期末簡報", 5), old(2, "準備期末報告", 5)]
    plan = merge.plan_merge(olds, [new("準備期末報告", 5)], "task")
    assert plan.update[0][0] == 2 and plan.delete == [1]


def test_deterministic_same_input_same_output():
    olds = [old(i, f"事項{i}號 準備資料", i) for i in range(1, 9)]
    news = [new(f"事項{i}號 準備資料", i) for i in (2, 4, 6, 9)]
    first = merge.plan_merge(olds, news, "task")
    for _ in range(5):
        shuffled = olds[:]
        random.shuffle(shuffled)
        assert merge.plan_merge(shuffled, news, "task") == first       # 舊項目順序不影響結果


def test_decisions_use_content_key():
    olds = [{"id": 1, "content": "採用方案A", "source_idx": 2, "edited_by_user": 1, "origin": "ai"}]
    plan = merge.plan_merge(olds, [{"content": "採用方案 A", "source_idx": 2}], "content")
    assert plan.dropped and not plan.insert


@pytest.mark.parametrize("item,locked", [
    ({"edited_by_user": 1}, True), ({"origin": "manual"}, True),
    ({"is_done": 1}, False), ({"is_new": 1}, False), ({}, False),
])
def test_is_locked_k4(item, locked):
    """K4：只有內容修改或手動新增算鎖定；勾選完成、is_new 不算。"""
    assert merge.is_locked(item) is locked
