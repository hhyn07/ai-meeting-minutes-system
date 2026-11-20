"""M02 可先行部分：LLM 輸出 schema v2、提示詞規則、重點與待確認事項的來源回填（規格書 v1.1 §5.4）。"""
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import llm_schema_v2 as v2  # noqa: E402

SEGS = [{"idx": 0, "start_sec": 1.5}, {"idx": 1, "start_sec": 30.0}, {"idx": 2, "start_sec": 61.0}]


def base(**over):
    data = {"overview": "概要", "key_points": [{"text": "重點一", "source_idx": 0}],
            "action_items": [], "decisions": []}
    data.update(over)
    return data


def test_valid_output_with_sources():
    out = v2.LLMOutputV2.model_validate(base(open_questions=[{"text": "預算誰批？", "source_idx": 2}]))
    assert out.key_points[0].source_idx == 0 and out.open_questions[0].text == "預算誰批？"


def test_open_questions_default_empty():
    assert v2.LLMOutputV2.model_validate(base()).open_questions == []


def test_acceptance_3_eight_open_questions_truncated_to_five_not_error():
    """驗收 3：mock 回傳 8 項待確認事項 → 保留前 5 項，不算格式錯誤。"""
    out = v2.LLMOutputV2.model_validate(base(open_questions=[{"text": f"問題{i}"} for i in range(8)]))
    assert [q.text for q in out.open_questions] == [f"問題{i}" for i in range(5)]


def test_acceptance_2_short_meeting_one_key_point_ok():
    assert len(v2.LLMOutputV2.model_validate(base()).key_points) == 1


@pytest.mark.parametrize("n,ok", [(0, False), (1, True), (7, True), (8, False)])
def test_key_points_count_limits(n, ok):
    data = base(key_points=[{"text": f"點{i}"} for i in range(n)])
    if ok:
        v2.LLMOutputV2.model_validate(data)
    else:
        with pytest.raises(ValidationError):
            v2.LLMOutputV2.model_validate(data)


def test_legacy_string_key_points_coerced():
    out = v2.LLMOutputV2.model_validate(base(key_points=["舊格式重點"], open_questions=["舊格式問題"]))
    assert out.key_points[0].text == "舊格式重點" and out.key_points[0].source_idx is None
    assert out.open_questions[0].source_idx is None


@pytest.mark.parametrize("raw,expected", [(3, 3), ("2", 2), (-1, None), ("x", None), (True, None), (None, None)])
def test_source_idx_cleaned_like_v1(raw, expected):
    out = v2.LLMOutputV2.model_validate(base(key_points=[{"text": "點", "source_idx": raw}]))
    assert out.key_points[0].source_idx == expected


def test_blank_text_rejected():
    with pytest.raises(ValidationError):
        v2.LLMOutputV2.model_validate(base(open_questions=[{"text": "  "}]))


def test_acceptance_1_resolve_sources_uses_segment_start_sec():
    """驗收 1：source_idx 指向存在的句子，source_sec 等於該句 start_sec；不存在 → 來源未確認。"""
    items = [v2.TextItem(text="a", source_idx=1), v2.TextItem(text="b", source_idx=99),
             v2.TextItem(text="c", source_idx=None)]
    assert v2.resolve_text_sources(items, SEGS) == [
        {"text": "a", "source_idx": 1, "source_sec": 30.0},
        {"text": "b", "source_idx": None, "source_sec": None},
        {"text": "c", "source_idx": None, "source_sec": None},
    ]
    assert v2.resolve_text_sources(items[:1], SEGS, has_timestamps=False)[0]["source_sec"] == 0.0


def test_prompt_rules_mention_both_fields():
    assert "open_questions" in v2.PROMPT_RULES_V2 and "source_idx" in v2.PROMPT_RULES_V2
