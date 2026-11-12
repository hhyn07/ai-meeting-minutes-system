"""Pydantic：LLM 輸出驗證與 API 回應模型。"""
from typing import Optional

from pydantic import BaseModel, Field, field_validator

UNASSIGNED = "未指定"


# ---------- LLM 輸出（第 8 節） ----------

class LLMActionItem(BaseModel):
    owner: str
    task: str
    due: Optional[str] = None
    source_sec: float = Field(ge=0)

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


class LLMDecision(BaseModel):
    content: str
    source_sec: float = Field(ge=0)

    @field_validator("content")
    @classmethod
    def _content(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("content 不可為空")
        return v


class LLMOutput(BaseModel):
    overview: str
    key_points: list[str] = Field(min_length=3, max_length=7)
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


class SummaryOut(BaseModel):
    overview: str
    key_points: list[str]


class ActionItemOut(BaseModel):
    owner: str
    task: str
    due: Optional[str] = None
    source_sec: float


class DecisionOut(BaseModel):
    content: str
    source_sec: float


class MeetingOut(BaseModel):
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
    transcript: Optional[list[Segment]] = None
    summary: Optional[SummaryOut] = None
    action_items: Optional[list[ActionItemOut]] = None
    decisions: Optional[list[DecisionOut]] = None
