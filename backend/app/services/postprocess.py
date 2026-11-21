"""摘要後處理鏈（K2 add_postprocessor）與基線的摘要策略。

pipeline 的摘要階段：
    ctx → 選摘要策略（預設 single）→ LLMOutput → run_postprocessors（序號小的先）→
    llm.resolve_sources（source_sec 一律由伺服器依句子 start_sec 回填，K5）→ 存檔

序號 100（基線）：來源編號驗證——不存在的 source_idx 改為 None（來源未確認）；M02 起也涵蓋 key_points、open_questions。
最後的 resolve_sources 仍會再驗一次，所以即使某個後處理器出錯被略過，來源也不會錯。
"""
from .. import hooks
from ..schemas import LLMOutput
from . import llm, prompt


def validate_sources(out: LLMOutput, ctx: hooks.Ctx) -> LLMOutput:
    """序號 100：source_idx 必須是逐字稿中存在的句編號，否則改為 None（涵蓋重點、待確認事項、待辦、決議）。"""
    valid = {s["idx"] for s in ctx.segments}

    def fix(item):
        return item if item.source_idx is None or item.source_idx in valid else item.model_copy(update={"source_idx": None})

    return out.model_copy(update={"key_points": [fix(k) for k in out.key_points],
                                  "open_questions": [fix(q) for q in out.open_questions],
                                  "action_items": [fix(a) for a in out.action_items],
                                  "decisions": [fix(d) for d in out.decisions]})


def summarize_single(segments: list[dict], ctx: hooks.Ctx) -> LLMOutput:
    """預設策略：整份逐字稿一次送出。沒有任何提示詞規則時，呼叫方式與 v0.3 完全相同。"""
    text = llm.build_transcript_text(segments, ctx.has_timestamps)
    rules = prompt.collect_rules(ctx)
    if rules:
        return llm.summarize(text, ctx.participants, rules=rules)
    return llm.summarize(text, ctx.participants)


def summarize(meeting: dict, segments: list[dict]):
    """摘要階段主流程：回傳 (LLMOutput, actions, decisions)。"""
    ctx = hooks.Ctx(meeting=meeting, segments=segments, has_timestamps=meeting["has_timestamps"],
                    participants=list(meeting["participants"]))
    out = hooks.choose_strategy(ctx).fn(segments, ctx)
    out = hooks.run_postprocessors(out, ctx)
    actions, decisions = llm.resolve_sources(out, segments, meeting["has_timestamps"])
    return out, actions, decisions
