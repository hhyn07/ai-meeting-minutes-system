import re
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .. import config, db
from ..errors import AppError
from ..schemas import MeetingCreated, MeetingOut
from ..services import audio, export, pipeline, stt

router = APIRouter(prefix="/api")

CHUNK = 1024 * 1024


def _validate_fields(
    title: str | None, meeting_date: str | None, participants: str | None, filename: str
) -> tuple[str, str, list[str]]:
    if title is None:
        title = Path(filename).stem  # 標題預設為檔名
    title = title.strip()
    if not title:
        raise AppError("VALIDATION_ERROR", 422, "標題不可空白")
    if len(title) > config.MAX_TITLE_LEN:
        raise AppError("VALIDATION_ERROR", 422, f"標題不可超過 {config.MAX_TITLE_LEN} 字")

    if meeting_date is None or not meeting_date.strip():
        meeting_date = date.today().isoformat()
    meeting_date = meeting_date.strip()
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", meeting_date):
            raise ValueError
        date.fromisoformat(meeting_date)
    except ValueError:
        raise AppError("VALIDATION_ERROR", 422, "日期格式錯誤，請使用 YYYY-MM-DD") from None

    names = [p.strip() for p in re.split(r"[,，]", participants or "") if p.strip()]
    if len(names) > config.MAX_PARTICIPANTS:
        raise AppError("VALIDATION_ERROR", 422, f"參與者最多 {config.MAX_PARTICIPANTS} 人")
    return title, meeting_date, names


@router.post("/meetings", status_code=201, response_model=MeetingCreated)
async def create_meeting(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    meeting_date: str | None = Form(None),
    participants: str | None = Form(None),
):
    filename = file.filename or "audio"
    title, meeting_date, names = _validate_fields(title, meeting_date, participants, filename)

    ext = Path(filename).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise AppError("UNSUPPORTED_FORMAT", 415,
                       f"不支援的檔案格式「{ext or '無副檔名'}」，請上傳 mp3、m4a 或 wav")

    meeting_id = str(uuid.uuid4())
    config.audio_dir().mkdir(parents=True, exist_ok=True)
    dest = config.audio_dir() / f"{meeting_id}{ext}"
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    try:
        with dest.open("wb") as out:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise AppError("FILE_TOO_LARGE", 413, f"檔案超過 {config.MAX_UPLOAD_MB} MB 上限")
                out.write(chunk)
        if size == 0:
            raise AppError("UNSUPPORTED_FORMAT", 415, "檔案是空的")
        try:
            duration = await run_in_threadpool(audio.probe_duration, dest)
        except audio.NotAudioError:
            raise AppError("UNSUPPORTED_FORMAT", 415, "無法辨識為可用的音檔，檔案可能已損毀") from None
        if duration > config.MAX_DURATION_MIN * 60:
            raise AppError("DURATION_TOO_LONG", 422,
                           f"音檔長度 {duration / 60:.1f} 分鐘，超過 {config.MAX_DURATION_MIN} 分鐘上限")
    except BaseException:
        dest.unlink(missing_ok=True)
        raise

    db.create_meeting(id=meeting_id, title=title, meeting_date=meeting_date,
                      participants=names, audio_path=str(dest), duration_sec=duration)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)
    return {"id": meeting_id, "status": "queued"}


def _require(meeting_id: str) -> dict:
    meeting = db.get_meeting(meeting_id)
    if meeting is None:
        raise AppError("NOT_FOUND", 404, "找不到這場會議")
    return meeting


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: str):
    meeting = _require(meeting_id)
    meeting.pop("audio_path", None)
    if meeting["status"] == "done":
        meeting.update(db.get_result(meeting_id))
    return meeting


@router.post("/meetings/{meeting_id}/retry", status_code=202, response_model=MeetingCreated)
def retry_meeting(meeting_id: str, background_tasks: BackgroundTasks):
    meeting = _require(meeting_id)
    if meeting["status"] != "failed":
        raise AppError("INVALID_STATE", 409, "只有失敗的會議可以重試")
    pipeline.prepare_retry(meeting)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)
    return {"id": meeting_id, "status": "queued"}


@router.get("/meetings/{meeting_id}/export.md")
def export_markdown(meeting_id: str):
    meeting = _require(meeting_id)
    if meeting["status"] != "done":
        raise AppError("INVALID_STATE", 409, "會議尚未完成，無法匯出")
    md = export.build_markdown(meeting, db.get_result(meeting_id))
    name = export.export_filename(meeting)
    disposition = f"attachment; filename=\"export.md\"; filename*=UTF-8''{quote(name)}"
    return Response(md.encode("utf-8"), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": disposition})


@router.get("/health")
def health():
    return {"status": "ok", "stt_ready": stt.is_ready()}
