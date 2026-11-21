"""M01 語意驗證（規格書 v1.1 §5.3）：負責人、期限、去重、來源未確認比例。

這個檔案只依賴 pydantic（LLMOutput）與 hooks，不需要 FastAPI／ffmpeg；端到端的測試在 test_validation_plugin.py。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import hooks  # noqa: E402
from app.schemas import UNASSIGNED, LLMOutput  # noqa: E402
from app.services import similarity, validators as v  # noqa: E402


def seg(idx, text, speaker=None, start=None):
    return {"idx": idx, "start_sec": float(idx * 5 if start is None else start), "end_sec": float(idx * 5 + 4),
            "speaker": speaker, "text": text}


SEGS = [
    seg(0, "今天確認期末專題的進度。", "小明"),
    seg(1, "前端畫面這週可以完成初版。", "小華"),
    seg(2, "測試資料我下週五前補齊。", "小明"),
    seg(3, "11月25日要交報告。", "小華"),
    seg(4, "請 Amy 先整理文件，三天內給我。", None),
]


def index(segments=None):
    return v.TranscriptIndex(segments if segments is not None else SEGS)


def output(actions=None, decisions=None):
    return LLMOutput.model_validate({
        "overview": "摘要", "key_points": ["重點"],
        "action_items": actions or [], "decisions": decisions or [],
    })


def action(task, owner="小明", due=None, idx=0):
    return {"owner": owner, "task": task, "due": due, "source_idx": idx}


def ctx(segments=None, participants=()):
    return hooks.Ctx(meeting={"template": "general"}, segments=segments if segments is not None else SEGS,
                     participants=list(participants))


# ============================================================
# 規則 1：負責人
# ============================================================

@pytest.mark.parametrize("owner,participants,expected", [
    ("小明", ["小明", "小華"], "小明"),                    # 在名單
    ("小強", ["小明", "小華"], UNASSIGNED),                # 不在名單、逐字稿也沒有
    ("Amy", ["小明"], "Amy"),                              # 不在名單，但逐字稿文字有出現
    ("小華", [], "小華"),                                  # 名單為空：只看逐字稿（說話者）
    ("小強", [], UNASSIGNED),                              # 名單為空且逐字稿沒有
    ("未指定", ["小明"], UNASSIGNED),                      # 已是未指定
    ("", ["小明"], UNASSIGNED),
    ("amy", [], "amy"),                                    # 大小寫不拘
    ("ＡＭＹ", [], "ＡＭＹ"),                              # 全形英文
    ("明", ["王小明"], UNASSIGNED),                        # 單字不做包含比對
    ("小明", ["王小明"], "小明"),                          # 暱稱：至少 2 字且包含於名單中的全名
])
def test_verify_owner(owner, participants, expected):
    assert v.verify_owner(owner, participants, index()) == expected


def test_owner_ascii_name_needs_whole_word():
    idx = index([seg(0, "We will have a meeting tomorrow")])
    assert v.verify_owner("a", [], idx) == "a"            # 「a」是整個英文字，有出現
    assert v.verify_owner("me", [], idx) == UNASSIGNED     # 「me」只是 meeting 的一部分
    assert v.verify_owner("Tom", [], idx) == UNASSIGNED


def test_owner_multiple_people_keeps_only_supported_names():
    assert v.verify_owner("小明、小華", ["小明", "小華"], index()) == "小明、小華"
    assert v.verify_owner("小明、小強", ["小明"], index()) == "小明"
    assert v.verify_owner("小強、小美", ["小明"], index()) == UNASSIGNED


def test_owner_speaker_only_counts_without_participants():
    idx = index([seg(0, "好的", "阿德")])
    assert v.verify_owner("阿德", [], idx) == "阿德"


# ============================================================
# 規則 2：期限
# ============================================================

@pytest.mark.parametrize("due,keywords", [
    ("下週五", ["下週", "週五"]),
    ("下週五前", ["下週", "週五"]),
    ("下禮拜五", ["下週", "週五"]),
    ("下星期五", ["下週", "週五"]),
    ("這週", ["本週"]),
    ("這個月底", ["本月", "月底"]),
    ("明日", ["明天"]),
    ("11/25", ["11月25日"]),
    ("2026-11-25", ["11月25日"]),
    ("十一月二十五號", ["11月25日"]),
    ("25號前", ["25日"]),
    ("兩個禮拜後", ["2週後"]),
    ("三天內", ["3天內"]),
    ("星期天", ["週日"]),
    ("下次會議前", ["下次會議"]),
    ("盡快", []),
])
def test_extract_due_keywords(due, keywords):
    assert v.extract_due_keywords(due) == keywords


@pytest.mark.parametrize("due,expected", [
    ("下週五", "下週五"),                  # 逐字稿有「下週五前」→ 保留
    ("下禮拜五", "下禮拜五"),              # 說法不同、意思相同 → 保留
    ("這週", "這週"),
    ("11/25", "11/25"),                    # 逐字稿寫「11月25日」
    ("十一月二十五號", "十一月二十五號"),   # 中文數字
    ("25號", "25號"),
    ("三天內", "三天內"),                  # 逐字稿「三天內」
    ("3天內", "3天內"),                    # 阿拉伯數字對中文數字
    ("下週三", None),                      # 「週三」沒出現過
    ("下下週五", None),                    # 「下下週」沒出現過
    ("12月1日", None),                     # 逐字稿沒有這個日期
    ("明天", None),
    ("月底", None),
    ("下週五、明天", None),                # 任一關鍵詞找不到即清除
    ("無", None),
    ("未定", None),
    ("N/A", None),
    ("", None),
    (None, None),
    ("盡快", None),                        # 沒有關鍵詞：整句要原樣出現
])
def test_verify_due(due, expected):
    assert v.verify_due(due, index()) == expected


def test_due_without_keywords_kept_when_phrase_appears_verbatim():
    idx = index([seg(0, "這件事請你盡快處理")])
    assert v.verify_due("盡快", idx) == "盡快"
    assert v.verify_due("盡快處理", idx) == "盡快處理"
    assert v.verify_due("儘快", idx) is None


def test_due_day_number_does_not_match_inside_longer_number():
    idx = index([seg(0, "預計 125日 完成")])
    assert v.verify_due("25日", idx) is None


def test_due_fullwidth_digits_and_dates_are_normalized():
    idx = index([seg(0, "報告１１月２５日要交")])
    assert v.verify_due("11/25", idx) == "11/25"


def test_chinese_numbers_conversion():
    assert v._cn_run_to_arabic("十") == "10"
    assert v._cn_run_to_arabic("十一") == "11"
    assert v._cn_run_to_arabic("二十") == "20"
    assert v._cn_run_to_arabic("二十五") == "25"
    assert v._cn_run_to_arabic("二〇二六") == "2026"
    assert v._cn_run_to_arabic("兩") == "2"
    assert v._cn_run_to_arabic("一百") == "一百"          # 不認得的形式原樣保留


# ============================================================
# 規則 1、2 的後處理器（序號 200）
# ============================================================

def test_postprocessor_200_unknown_owner_and_due_are_cleared():
    out = output([
        action("補測試資料", owner="小強", due="下週五", idx=2),    # 負責人不明、期限有依據
        action("交報告", owner="小明", due="12月1日", idx=3),       # 負責人 OK、期限沒依據
        action("整理文件", owner="Amy", due="三天內", idx=4),       # 都有依據
    ])
    fixed = v.validate_owners_and_due(out, ctx(participants=["小明", "小華"]))
    assert [(a.owner, a.due) for a in fixed.action_items] == [
        (UNASSIGNED, "下週五"), ("小明", None), ("Amy", "三天內")]


def test_postprocessor_200_does_not_mutate_input_and_keeps_other_fields():
    out = output([action("補測試資料", owner="小強", due="明天", idx=2)])
    fixed = v.validate_owners_and_due(out, ctx())
    assert out.action_items[0].owner == "小強" and out.action_items[0].due == "明天"
    assert fixed.action_items[0].task == "補測試資料" and fixed.action_items[0].source_idx == 2
    assert fixed.overview == out.overview and fixed.key_points == out.key_points


def test_postprocessor_200_empty_participants_only_checks_transcript():
    out = output([action("a", owner="小華"), action("b", owner="路人")])
    fixed = v.validate_owners_and_due(out, ctx(participants=[]))
    assert [a.owner for a in fixed.action_items] == ["小華", UNASSIGNED]


# ============================================================
# 規則 3：去重（序號 300）
# ============================================================

TASK = "補齊三份範例會議的測試資料"


def test_dedupe_same_source_and_similar_text_merges():
    out = output([action(TASK, idx=5), action(TASK + "。", idx=5)])
    assert len(v.dedupe_items(out, ctx()).action_items) == 1


@pytest.mark.parametrize("gap,merged", [(0, True), (1, True), (2, True), (3, False)])
def test_dedupe_source_gap_boundary(gap, merged):
    out = output([action(TASK, idx=5), action(TASK, idx=5 + gap)])
    assert (len(v.dedupe_items(out, ctx()).action_items) == 1) is merged


@pytest.mark.parametrize("a,b", [(None, 3), (3, None), (None, None)])
def test_dedupe_missing_source_skips_the_source_condition(a, b):
    out = output([action(TASK, idx=a), action(TASK, idx=b)])
    assert len(v.dedupe_items(out, ctx()).action_items) == 1


def test_dedupe_threshold_boundary_is_inclusive(monkeypatch):
    out = output([action("甲事項", idx=1), action("乙事項", idx=1)])
    monkeypatch.setattr(similarity, "similar", lambda a, b: 0.8)
    assert len(v.dedupe_items(out, ctx()).action_items) == 1        # 剛好等於門檻 → 合併
    monkeypatch.setattr(similarity, "similar", lambda a, b: 0.7999)
    assert len(v.dedupe_items(out, ctx()).action_items) == 2        # 差一點 → 不合併


def test_dedupe_dissimilar_text_not_merged():
    out = output([action("補齊測試資料", idx=1), action("整理部署方式的比較", idx=1)])
    assert len(v.dedupe_items(out, ctx()).action_items) == 2


def test_dedupe_keeps_earlier_source_regardless_of_order():
    out = output([action(TASK, idx=6), action(TASK, idx=5)])
    kept = v.dedupe_items(out, ctx()).action_items
    assert len(kept) == 1 and kept[0].source_idx == 5


def test_dedupe_prefers_item_that_has_a_source():
    out = output([action(TASK, idx=None), action(TASK, idx=4)])
    kept = v.dedupe_items(out, ctx()).action_items
    assert len(kept) == 1 and kept[0].source_idx == 4


def test_dedupe_different_named_owners_are_not_duplicates():
    out = output([action(TASK, owner="小明", idx=5), action(TASK, owner="小華", idx=5)])
    assert len(v.dedupe_items(out, ctx()).action_items) == 2


def test_dedupe_fills_missing_owner_and_due_from_dropped_item():
    out = output([action(TASK, owner=UNASSIGNED, due=None, idx=4), action(TASK, owner="小明", due="下週五", idx=5)])
    kept = v.dedupe_items(out, ctx()).action_items
    assert len(kept) == 1
    assert (kept[0].owner, kept[0].due, kept[0].source_idx) == ("小明", "下週五", 4)


def test_dedupe_decisions_use_content_and_keep_order_of_survivors():
    out = output(decisions=[
        {"content": "簡報統一使用學校的範本", "source_idx": 3},
        {"content": "下次會議改到星期三晚上", "source_idx": 7},
        {"content": "簡報統一使用學校範本", "source_idx": 4},
    ])
    kept = v.dedupe_items(out, ctx()).decisions
    assert [d.content for d in kept] == ["簡報統一使用學校的範本", "下次會議改到星期三晚上"]


def test_dedupe_is_deterministic():
    out = output([action(TASK, idx=i % 4) for i in range(6)] + [action("別的事情要做", idx=2)])
    first = [a.model_dump() if hasattr(a, "model_dump") else vars(a) for a in v.dedupe_items(out, ctx()).action_items]
    second = [a.model_dump() if hasattr(a, "model_dump") else vars(a) for a in v.dedupe_items(out, ctx()).action_items]
    assert first == second


def test_dedupe_threshold_from_env(monkeypatch):
    monkeypatch.delenv("DEDUP_SIM_THRESHOLD", raising=False)
    assert v.dedup_threshold() == 0.8
    monkeypatch.setenv("DEDUP_SIM_THRESHOLD", "0.5")
    assert v.dedup_threshold() == 0.5
    for bad in ("abc", "1.5", "-1", " "):
        monkeypatch.setenv("DEDUP_SIM_THRESHOLD", bad)
        assert v.dedup_threshold() == 0.8


# ============================================================
# 來源未確認比例（meeting_view；前端橫幅 > 50% 才出現）
# ============================================================

def row(idx, sec="auto", **extra):
    return {"source_idx": idx, "source_sec": (None if idx is None else 1.0) if sec == "auto" else sec, **extra}


@pytest.mark.parametrize("actions,decisions,expected", [
    ([row(1), row(2)], [row(3)], 0.0),
    ([row(None)], [], 1.0),
    ([row(1), row(None)], [], 0.5),                       # 剛好 50%（橫幅不顯示）
    ([row(None), row(None)], [row(1)], 2 / 3),            # 待辦與決議合併計算
    ([], [], None),                                       # 沒有項目 → None
    (None, None, None),
])
def test_unverified_ratio(actions, decisions, expected):
    r = v.unverified_ratio(actions, decisions)
    assert r == expected if expected is None else abs(r - expected) < 1e-9


def test_unverified_ratio_excludes_manual_items():
    assert v.unverified_ratio([row(None, origin="manual"), row(None, origin="manual")], []) is None
    assert v.unverified_ratio([row(None, origin="manual"), row(None), row(1)], []) == 0.5


def test_unverified_ratio_legacy_time_only_source_counts_as_confirmed():
    assert v.unverified_ratio([{"source_idx": None, "source_sec": 65.0}], []) == 0.0


def test_meeting_view_adds_field_only_for_done_meetings():
    done = {"status": "done", "action_items": [row(None), row(None)], "decisions": [row(1)]}
    hooks_saved = hooks.snapshot()
    try:
        hooks.add_meeting_view(v.add_unverified_ratio)
        added = hooks.run_meeting_views(done)
        assert added == {"unverified_ratio"} and abs(done["unverified_ratio"] - 2 / 3) < 1e-9
        busy = {"status": "summarizing", "transcript": []}
        assert hooks.run_meeting_views(busy) == set() and "unverified_ratio" not in busy
    finally:
        hooks.restore(hooks_saved)


def test_banner_threshold_constant_matches_spec():
    assert v.UNVERIFIED_BANNER_RATIO == 0.5


# ============================================================
# 登記
# ============================================================

def test_plugin_registers_orders_200_300_and_view():
    saved = hooks.snapshot()
    try:
        from app.plugins import validation  # noqa: F401  匯入即登記
        pp = hooks._state["postprocessors"]
        assert pp[200] is v.validate_owners_and_due and pp[300] is v.dedupe_items
        assert v.add_unverified_ratio in hooks._state["meeting_views"]
    finally:
        hooks.restore(saved)


def test_full_chain_200_then_300_with_real_hooks():
    saved = hooks.snapshot()
    try:
        hooks._state["postprocessors"].clear()
        hooks.add_postprocessor(v.validate_owners_and_due, 200)
        hooks.add_postprocessor(v.dedupe_items, 300)
        out = output([
            action(TASK, owner="小強", due="下週五", idx=2),
            action(TASK, owner="小強", due="下週五", idx=3),
        ])
        fixed = hooks.run_postprocessors(out, ctx(participants=["小明"]))
        # 先驗證（小強 → 未指定），再去重（兩項都是未指定，來源相差 1 → 合併）
        assert len(fixed.action_items) == 1
        assert fixed.action_items[0].owner == UNASSIGNED and fixed.action_items[0].due == "下週五"
    finally:
        hooks.restore(saved)
