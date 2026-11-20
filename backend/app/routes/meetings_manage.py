"""會議的修改與刪除（含只刪音檔）。"""
import shutil
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import Response

from .. import config, db
from ..errors import AppError
from ..schemas import MeetingCreated, MeetingPatch
from ..services import pipeline
from ._shared import _check_date, _check_participants, _check_title, _require, _require_idle

router = APIRouter(prefix="/api")


@router.patch("/meetings/{meeting_id}", response_model=MeetingCreated)
def patch_meeting(meeting_id: str, body: MeetingPatch):
    meeting = _require(meeting_id)
    _require_idle(meeting, "修改")
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        raise AppError("VALIDATION_ERROR", 422, "沒有要修改的欄位")
    kwargs = {}
    if "title" in fields:
        kwargs["title"] = _check_title(fields["title"] or "")
    if "meeting_date" in fields:
        kwargs["meeting_date"] = _check_date(fields["meeting_date"] or "")
    if "participants" in fields:
        kwargs["participants"] = _check_participants(fields["participants"])
    db.update_meeting_fields(meeting_id, **kwargs)
    return {"id": meeting_id, "status": meeting["status"]}


@router.delete("/meetings/{meeting_id}", status_code=204)
def delete_meeting(meeting_id: str):
    meeting = _require(meeting_id)
    _require_idle(meeting, "刪除")
    audio_path = db.delete_meeting(meeting_id)          # 逐字稿、摘要、待辦、決議級聯刪除
    if audio_path:
        Path(audio_path).unlink(missing_ok=True)
    shutil.rmtree(config.tmp_dir() / meeting_id, ignore_errors=True)
    return Response(status_code=204)


@router.delete("/meetings/{meeting_id}/audio")
def delete_meeting_audio(meeting_id: str):
    meeting = _require(meeting_id)
    _require_idle(meeting, "刪除音檔")
    if meeting["input_type"] == "audio" and not meeting["transcript_complete"]:
        raise AppError("INVALID_STATE", 409, "逐字稿尚未完成，刪除音檔後將無法重試轉寫")
    if meeting["audio_path"]:
        pipeline.delete_audio_file(meeting_id, meeting["audio_path"])
    return {"id": meeting_id, "audio_available": False}
