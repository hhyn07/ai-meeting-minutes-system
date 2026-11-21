"""M02 待確認事項與重點來源的登記入口（只登記，邏輯在 services/open_questions.py）。

沒有登記就沒有這個功能的提示詞規則與去重；但 LLMOutput 的 schema 與來源回填屬於基線，仍會運作
（open_questions 缺漏時為 []）。
"""
from .. import hooks
from ..services import open_questions

hooks.add_prompt_rule(open_questions.prompt_rule)
hooks.add_postprocessor(open_questions.dedupe_text_items, open_questions.DEDUPE_ORDER)
