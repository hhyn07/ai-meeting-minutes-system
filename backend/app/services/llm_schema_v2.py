"""M02 的 LLM 輸出 schema v2 與提示詞規則（規格書 v1.1 §5.4；形狀見 K6）。

與 v1（schemas.LLMOutput）的差別：
- key_points：字串陣列 → [{text, source_idx}]（1 到 7 項）
- 新增 open_questions：[{text, source_idx}]（0 到 5 項；超過 5 項保留前 5 項，**不視為格式錯誤**）
- action_items、decisions 不變

狀態：**尚未接上摘要管線**。存進資料庫需要 S0-A PR 5 的 K6 形狀變更（key_points 物件化，
現有前端會壞，見 docs/modules/S0-A/issues.md S0A-006），等與 B 約好合併時機後再切換。
"""
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from ..schemas import LLMActionItem, LLMDecision, _clean_idx

MAX_KEY_POINTS = 7
MAX_OPEN_QUESTIONS = 5

# 附加在 v1 SYSTEM_PROMPT 規則之後（切換到 v2 時使用）
PROMPT_RULES_V2 = """- key_points 每一項改為物件：text（字串，繁體中文）、source_idx（整數，該重點最早出現處的句編號）。
- open_questions：0 到 5 項待確認事項，每項含 text 與 source_idx。無法由逐字稿判斷、需要與會者之後確認的事項放在這裡，不要硬歸類為待辦或決議；沒有就回傳空陣列。"""


class TextItem(BaseModel):
    """重點或待確認事項。"""
    text: str
    source_idx: Optional[int] = None

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("text 不可為空")
        return v

    @field_validator("source_idx", mode="before")
    @classmethod
    def _idx(cls, v):
        return _clean_idx(v)


def _coerce_items(v: Any) -> Any:
    """容錯：模型偶爾仍回傳字串陣列，轉成 {text, source_idx: None}。"""
    if isinstance(v, list):
        return [{"text": x} if isinstance(x, str) else x for x in v]
    return v


class LLMOutputV2(BaseModel):
    overview: str
    key_points: list[TextItem] = Field(min_length=1, max_length=MAX_KEY_POINTS)
    open_questions: list[TextItem] = Field(default_factory=list)
    action_items: list[LLMActionItem]
    decisions: list[LLMDecision]

    @field_validator("overview")
    @classmethod
    def _overview(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("overview 不可為空")
        return v

    @field_validator("key_points", mode="before")
    @classmethod
    def _key_points(cls, v):
        return _coerce_items(v)

    @field_validator("open_questions", mode="before")
    @classmethod
    def _open_questions(cls, v):
        # 超過上限保留前 5 項，不讓整份輸出因此驗證失敗（§5.4）
        v = _coerce_items(v if v is not None else [])
        return v[:MAX_OPEN_QUESTIONS] if isinstance(v, list) else v


def resolve_text_sources(items: list[TextItem], segments: list[dict[str, Any]],
                         has_timestamps: bool = True) -> list[dict[str, Any]]:
    """重點／待確認事項的來源回填（K5）：source_idx 必須存在；source_sec 一律取該句的 start_sec，
    不採信模型的秒數；沒有時間戳記的會議 source_sec 為 0.0（與 llm.resolve_sources 相同）。"""
    by_idx = {s["idx"]: s for s in segments}
    out = []
    for it in items:
        seg = by_idx.get(it.source_idx) if it.source_idx is not None else None
        if seg is None:
            out.append({"text": it.text, "source_idx": None, "source_sec": None})
        else:
            out.append({"text": it.text, "source_idx": seg["idx"],
                        "source_sec": seg["start_sec"] if has_timestamps else 0.0})
    return out
