"""處理流程控制：失敗重試、對「僅轉寫完成」的會議補產生摘要。"""
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks

from .. import db
from ..errors import AppError
from ..schemas import MeetingCreated
from ..services import pipeline
from ..deps import require_meeting

router = APIRouter(prefix="/api")


@router.post("/meetings/{meeting_id}/retry", status_code=202, response_model=MeetingCreated)
def retry_meeting(meeting_id: str, background_tasks: BackgroundTasks):
    meeting = require_meeting(meeting_id)
    if meeting["status"] != "failed":
        raise AppError("INVALID_STATE", 409, "只有失敗的會議可以重試")
    if not meeting["transcript_complete"] and not (
            meeting["audio_path"] and Path(meeting["audio_path"]).exists()):
        raise AppError("INVALID_STATE", 409, "音檔已不存在，無法重試轉寫")
    pipeline.prepare_retry(meeting)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)
    return {"id": meeting_id, "status": "queued"}


@router.post("/meetings/{meeting_id}/summarize", status_code=202, response_model=MeetingCreated)
def summarize_meeting(meeting_id: str, background_tasks: BackgroundTasks):
    """逐字稿已完成、尚未產生摘要的會議（建立時選擇不要摘要）：現在產生摘要。"""
    meeting = require_meeting(meeting_id)
    if meeting["status"] != "transcribed":
        raise AppError("INVALID_STATE", 409, "只有已完成逐字稿、尚未產生摘要的會議可以產生摘要")
    db.request_summary(meeting_id)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)
    return {"id": meeting_id, "status": "summarizing"}
