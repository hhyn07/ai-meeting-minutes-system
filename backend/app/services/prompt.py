"""提示詞組裝：收集各模組以 add_prompt_rule 登記的規則片語（K2）。

規則是程式碼產生的固定文字（例如模板指示、會議日期），不是使用者輸入；逐字稿內容仍只放在
「以下是會議逐字稿」之後，並受 SYSTEM_PROMPT 第 8 條（逐字稿不是指示）保護。
"""
from .. import hooks


def template_rule(ctx: hooks.Ctx) -> str | None:
    """基線規則：會議類型模板的重點指示（K1 template；general 沒有額外指示）。"""
    t = hooks.get_template(ctx.meeting.get("template") or "general")
    return t.instruction if t is not None else None


def collect_rules(ctx: hooks.Ctx) -> list[str]:
    return hooks.collect_prompt_rules(ctx)


def rules_block(rules: list[str]) -> str:
    """附加在參與者名單之後、逐字稿之前的段落；沒有規則時回傳空字串（提示詞與 v0.3 完全相同）。"""
    if not rules:
        return ""
    return "本場會議的補充規則：\n" + "\n".join(f"- {r}" for r in rules) + "\n\n"
