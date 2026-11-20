"""Pydantic：Gemini 輸出驗證（逐字稿與摘要）與 API 回應模型。"""
from typing import Optional, Union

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


class LLMOutput(BaseModel):
    overview: str
    key_points: list[str] = Field(min_length=1, max_length=7)
    action_items: list[LLMActionItem]
    decisions: list[LLMDecision]

    @field_validator("overview")
    @classmethod
    def _overview(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("overview 不可為空")
        return v

    @field_validator("key_points")
    @classmethod
    def _points(cls, v):
        v = [p.strip() for p in v]
        if any(not p for p in v):
            raise ValueError("key_points 不可含空字串")
        return v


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


class ActionItemOut(BaseModel):
    id: int
    owner: str
    task: str
    due: Optional[str] = None
    is_done: bool = False
    source_idx: Optional[int] = None
    source_sec: Optional[float] = None   # None = 來源未確認


class DecisionOut(BaseModel):
    id: int
    content: str
    source_idx: Optional[int] = None
    source_sec: Optional[float] = None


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


class ActionItemPatch(BaseModel):
    is_done: bool
