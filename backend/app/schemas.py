"""Pydantic：Gemini 輸出驗證（逐字稿與摘要）與 API 回應模型。"""
import re
from typing import Any, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

UNASSIGNED = "未指定"


# ---------- Gemini 語音轉文字輸出 ----------

class STTSegment(BaseModel):
    start: str          # MM:SS，相對於送出的這一段音訊開頭
    text: str

    @field_validator("start", mode="before")
    @classmethod
    def _start(cls, v):
        return "" if v is None else str(v)

    @field_validator("text", mode="before")
    @classmethod
    def _text(cls, v):
        return "" if v is None else str(v)


class STTOutput(BaseModel):
    segments: list[STTSegment]


# ---------- Gemini 摘要輸出 ----------

def _clean_idx(v):
    """來源句編號容錯：不是非負整數就視為沒有來源，之後標為「來源未確認」。"""
    if v is None or isinstance(v, bool):
        return None
    try:
        i = int(v)
    except (TypeError, ValueError):
        return None
    return i if i >= 0 else None


class LLMActionItem(BaseModel):
    owner: str
    task: str
    due: Optional[str] = None
    source_idx: Optional[int] = None

    @field_validator("owner", mode="before")
    @classmethod
    def _owner(cls, v):
        v = (v or "").strip() if isinstance(v, str) or v is None else v
        return v or UNASSIGNED

    @field_validator("due", mode="before")
    @classmethod
    def _due(cls, v):
        if v is None:
            return None
        v = str(v).strip()
        return v or None

    @field_validator("task")
    @classmethod
    def _task(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("task 不可為空")
        return v

    @field_validator("source_idx", mode="before")
    @classmethod
    def _idx(cls, v):
        return _clean_idx(v)


class LLMDecision(BaseModel):
    content: str
    source_idx: Optional[int] = None

    @field_validator("content")
    @classmethod
    def _content(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("content 不可為空")
        return v

    @field_validator("source_idx", mode="before")
    @classmethod
    def _idx(cls, v):
        return _clean_idx(v)


MAX_OPEN_QUESTIONS = 5      # 待確認事項上限（規格書 §5.4）：超過時保留前 5 項，不視為格式錯誤


class LLMTextItem(BaseModel):
    """重點、待確認事項（LLM 輸出 v2，M02）：文字＋來源句編號。

    來源秒數不由模型提供：source_sec 一律由伺服器依該句 start_sec 回填（K5）。
    """
    text: str
    source_idx: Optional[int] = None

    @field_validator("text")
    @classmethod
    def _text(cls, v):
        # 單行文字：內部換行改成空白，避免把 Markdown 匯出的結構弄亂（例如夾帶「## 標題」）
        v = re.sub(r"\s*[\r\n]+\s*", " ", v).strip()
        if not v:
            raise ValueError("text 不可為空")
        return v

    @field_validator("source_idx", mode="before")
    @classmethod
    def _idx(cls, v):
        return _clean_idx(v)


def _as_item(x: Any) -> Any:
    """相容 v1：字串視為沒有來源的項目。"""
    return {"text": x} if isinstance(x, str) else x


def _usable_question(x: Any) -> bool:
    """待確認事項是選填的附加內容：空白或形狀不對的項目直接略過，不讓整份摘要因此失敗。"""
    if isinstance(x, LLMTextItem):          # 程式內部組裝的物件（已驗證過）
        return True
    return isinstance(x, dict) and isinstance(x.get("text"), str) and bool(x["text"].strip())


class LLMOutput(BaseModel):
    overview: str
    key_points: list[LLMTextItem] = Field(min_length=1, max_length=7)
    # default_factory（不是 default=[]）：JSON schema 不會帶出 default，避免部分版本的
    # Gemini SDK 以「response schema 不支援 default」拒絕請求；欄位缺漏時 Python 端仍為 []。
    open_questions: list[LLMTextItem] = Field(default_factory=list)
    action_items: list[LLMActionItem]
    decisions: list[LLMDecision]

    @field_validator("overview")
    @classmethod
    def _overview(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("overview 不可為空")
        return v

    @field_validator("key_points", mode="before")
    @classmethod
    def _points_in(cls, v):
        return [_as_item(x) for x in v] if isinstance(v, list) else v

    @field_validator("open_questions", mode="before")
    @classmethod
    def _questions_in(cls, v):
        if v is None:
            return []
        if isinstance(v, (str, dict)):
            v = [v]
        if not isinstance(v, list):
            return []
        return [x for x in (_as_item(i) for i in v) if _usable_question(x)]

    @field_validator("open_questions")
    @classmethod
    def _questions_cap(cls, v):
        return v[:MAX_OPEN_QUESTIONS]


# ---------- API 回應 ----------

class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class MeetingCreated(BaseModel):
    id: str
    status: str


class Segment(BaseModel):
    idx: int
    start_sec: float
    end_sec: float
    speaker: Optional[str] = None
    text: str


class TextItemOut(BaseModel):
    """重點、待確認事項（K6）。source_sec 為 None＝來源未確認（K5）。"""
    text: str
    source_idx: Optional[int] = None
    source_sec: Optional[float] = None


class SummaryOut(BaseModel):
    overview: str
    key_points: list[TextItemOut]      # S0-A PR 5b 起為物件形狀；舊資料的字串由 db.text_items 轉接
    open_questions: list[TextItemOut] = []   # M02：待確認事項（K6）；舊會議沒有，回傳 []
    edited_by_user: bool = False             # M04：概要或重點被人工改過（K4 鎖定）


class ActionItemOut(BaseModel):
    id: int
    owner: str
    task: str
    due: Optional[str] = None
    is_done: bool = False
    source_idx: Optional[int] = None
    source_sec: Optional[float] = None   # None = 來源未確認
    due_date: Optional[str] = None       # K1：YYYY-MM-DD（M04 驗證、M13a 填入、M13b 顯示）
    edited_by_user: bool = False         # M04：K4 鎖定（人工修改過）
    is_new: bool = False                 # M05 設為 true；M04 於編輯、勾選、確認後清除
    origin: str = "ai"                   # "ai"｜"manual"（手動新增＝鎖定，且沒有來源，K5）


class DecisionOut(BaseModel):
    id: int
    content: str
    source_idx: Optional[int] = None
    source_sec: Optional[float] = None
    edited_by_user: bool = False
    is_new: bool = False
    origin: str = "ai"


class MeetingOut(BaseModel):
    # 允許擴充點（hooks.add_meeting_view）加欄位，例如 summary_stale、unverified_ratio（K2）
    model_config = ConfigDict(extra="allow")

    id: str
    title: str
    meeting_date: str
    participants: list[str]
    duration_sec: Optional[float] = None
    status: str
    failed_stage: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str
    updated_at: str
    input_type: str = "audio"
    template: str = "general"           # 會議類型模板 id（K1；S0-A PR 5a 起可設定）
    is_demo: bool = False               # 示範會議（K1，由 M06 寫入）
    want_summary: bool = True
    keep_audio: bool = True
    audio_available: bool = False
    has_timestamps: bool = True
    transcript_complete: bool = False   # True＝逐字稿已完整，可下載
    chunks_total: int = 0
    chunks_done: int = 0
    transcript: list[Segment] = []      # 轉寫進行中也會逐段出現
    summary: Optional[SummaryOut] = None
    action_items: Optional[list[ActionItemOut]] = None
    decisions: Optional[list[DecisionOut]] = None


class MeetingListItem(BaseModel):
    id: str
    title: str
    meeting_date: str
    participants: list[str]
    duration_sec: Optional[float] = None
    status: str
    failed_stage: Optional[str] = None
    input_type: str = "audio"
    is_demo: bool = False               # 示範會議（K1：列表要顯示徽章）
    transcript_complete: bool = False
    action_total: int = 0
    action_done: int = 0
    created_at: str


class MeetingList(BaseModel):
    items: list[MeetingListItem]
    total: int


class MeetingPatch(BaseModel):
    title: Optional[str] = None
    meeting_date: Optional[str] = None
    participants: Optional[Union[str, list[str]]] = None
    template: Optional[str] = None       # 會議類型模板 id；必須是已登記的模板（K1）
