"""M02 待確認事項與重點來源（規格書 v1.1 §5.4）：提示詞規則與重點／待確認事項的去重。

LLM 輸出 schema（key_points、open_questions 的物件形狀與 0～5 項上限）在 schemas.py 的 LLMOutput；
來源回填在 llm.resolve_text_sources、postprocess.validate_sources（序號 100）。本檔放 M02 自己的邏輯，
由 plugins/open_questions.py 登記到擴充點：

| 擴充點 | 函式 | 內容 |
|---|---|---|
| add_prompt_rule | prompt_rule | 什麼該放進 open_questions、不要硬歸類為待辦或決議；重點也要填來源 |
| add_postprocessor(350) | dedupe_text_items | 重點、待確認事項各自去重（M01-006 移交的部分） |

序號 350 介於 M01 的去重（300）與 M13a 的 due_date（400）之間；規格書 K2 的保留序號表沒有為 M02 保留序號，
這裡選用未被占用的 350（見 docs/modules/M02/PR1-open-questions.md 決定 D-3）。

日誌衛生（H-7）：本模組不寫任何日誌；例外由 hooks 的隔離層記錄（只含擴充點名稱與例外類型）。
"""
from __future__ import annotations

from typing import Any

from ..schemas import MAX_OPEN_QUESTIONS
from . import validators

DEDUPE_ORDER = 350

# 固定的程式碼文字（不是使用者輸入）；逐字稿仍只出現在「以下是會議逐字稿」之後（SYSTEM_PROMPT 規則 8）
PROMPT_RULE = (
    "凡是逐字稿中無法判斷結論、需要與會者之後再確認的事項（例如尚未決定的選項、缺少的資訊、待查證的數字），"
    f"放入 open_questions（最多 {MAX_OPEN_QUESTIONS} 項，以簡短的待確認語氣描述）；"
    "不要硬歸類為待辦（沒有人認領行動）或決議（沒有明確拍板），也不要把已列為待辦或決議的內容重複放進 open_questions。"
    "key_points 與 open_questions 的每一項都要填 source_idx（最早出現處的句編號，只能使用逐字稿中出現過的編號）。"
)


def prompt_rule(ctx: Any) -> str:
    """add_prompt_rule：每場會議都附加（不依模板而變）。"""
    return PROMPT_RULE


def dedupe_text_items(out, ctx):
    """序號 350：重點、待確認事項各自去重。

    沿用 M01 的規則與門檻（來源相同或相差 ≤ 2、任一方無來源則略過此條件，且相似度 ≥ DEDUP_SIM_THRESHOLD），
    保留來源較早者。不跨清單比對：重點與待確認事項講同一件事是不同的資訊（「已知」與「未決」），不合併。
    """
    threshold = validators.dedup_threshold()
    key_points = validators.dedupe(list(out.key_points), lambda p: p.text, threshold)
    questions = validators.dedupe(list(out.open_questions), lambda q: q.text, threshold)
    return out.model_copy(update={"key_points": key_points, "open_questions": questions})
