"""M01 語意驗證的登記（只放登記，邏輯在 services/validators.py）。"""
from .. import hooks
from ..schemas import LLMOutput
from ..services import validators


def owner_and_due(out: LLMOutput, ctx: hooks.Ctx) -> LLMOutput:
    """後處理 200：負責人不在名單也不在逐字稿 →「未指定」；期限在逐字稿找不到依據 → None。"""
    fixed = [a.model_copy(update={"owner": validators.check_owner(a.owner, ctx.participants, ctx.segments),
                                  "due": validators.check_due(a.due, ctx.segments)})
             for a in out.action_items]
    return out.model_copy(update={"action_items": fixed})


def dedup_items(out: LLMOutput, ctx: hooks.Ctx) -> LLMOutput:
    """後處理 300：待辦、決議各自去重。"""
    return out.model_copy(update={
        "action_items": validators.dedup(out.action_items, lambda a: a.task),
        "decisions": validators.dedup(out.decisions, lambda d: d.content),
    })


def add_unverified_ratio(meeting: dict) -> None:
    """meeting_view：已完成的會議加上 unverified_ratio（> 0.5 時前端顯示橫幅）。"""
    if meeting.get("status") == "done" and meeting.get("action_items") is not None:
        meeting["unverified_ratio"] = round(
            validators.unverified_ratio(meeting["action_items"], meeting.get("decisions") or []), 3)


hooks.add_postprocessor(owner_and_due, 200)
hooks.add_postprocessor(dedup_items, 300)
hooks.add_meeting_view(add_unverified_ratio)
