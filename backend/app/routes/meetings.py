import re
import shutil
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, File, Form, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .. import config, db
from ..errors import AppError
from ..schemas import (ActionItemOut, ActionItemPatch, MeetingCreated, MeetingList, MeetingOut,
                       MeetingPatch)
from ..services import audio, export, pipeline, transcript_import

router = APIRouter(prefix="/api")

CHUNK = 1024 * 1024
STATUSES = ("queued", "transcribing", "summarizing", "transcribed", "done", "failed")


# ---------- 欄位驗證 ----------

def _check_title(title: str) -> str:
    title = (title or "").strip()
    if not title:
        raise AppError("VALIDATION_ERROR", 422, "標題不可空白")
    if len(title) > config.MAX_TITLE_LEN:
        raise AppError("VALIDATION_ERROR", 422, f"標題不可超過 {config.MAX_TITLE_LEN} 字")
    return title


def _check_date(value: str | None) -> str:
    if value is None or not value.strip():
        return date.today().isoformat()
    value = value.strip()
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise AppError("VALIDATION_ERROR", 422, "日期格式錯誤，請使用 YYYY-MM-DD") from None
    return value


def _check_participants(value: str | list[str] | None) -> list[str]:
    if isinstance(value, list):
        names = [p.strip() for p in value if isinstance(p, str) and p.strip()]
    else:
        names = [p.strip() for p in re.split(r"[,，]", value or "") if p.strip()]
    if len(names) > config.MAX_PARTICIPANTS:
        raise AppError("VALIDATION_ERROR", 422, f"參與者最多 {config.MAX_PARTICIPANTS} 人")
    return names


def _present(upload: UploadFile | None) -> bool:
    return upload is not None and bool(upload.filename)


def _disposition(name: str, fallback: str) -> str:
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name)}"


# ---------- 建立 ----------

@router.post("/meetings", status_code=201, response_model=MeetingCreated)
async def create_meeting(
    background_tasks: BackgroundTasks,
    file: UploadFile | None = File(None),
    transcript_file: UploadFile | None = File(None),
    transcript_text: str | None = Form(None),
    title: str | None = Form(None),
    meeting_date: str | None = Form(None),
    participants: str | None = Form(None),
    keep_audio: bool = Form(True),
    summarize: bool = Form(True),
):
    """音檔、逐字稿檔案、貼上的逐字稿三者擇一。"""
    has_audio, has_tfile = _present(file), _present(transcript_file)
    has_text = bool(transcript_text and transcript_text.strip())
    if has_audio + has_tfile + has_text != 1:
        raise AppError("VALIDATION_ERROR", 422, "請在音檔、逐字稿檔案、貼上逐字稿三者中擇一提供")

    if db.count_queued() >= config.MAX_QUEUED:
        raise AppError("QUEUE_FULL", 429, f"排隊中的會議已達 {config.MAX_QUEUED} 場上限，請稍後再試")

    source_name = (file.filename if has_audio else transcript_file.filename if has_tfile else "") or ""
    if title is None:
        title = Path(source_name).stem or f"逐字稿 {date.today().isoformat()}"
    title = _check_title(title)
    meeting_date = _check_date(meeting_date)
    names = _check_participants(participants)
    meeting_id = str(uuid.uuid4())

    if has_audio:
        await _create_from_audio(background_tasks, meeting_id, file, title, meeting_date, names,
                                 keep_audio, summarize)
    else:
        await _create_from_transcript(background_tasks, meeting_id, transcript_file, transcript_text,
                                      title, meeting_date, names, summarize)
    return {"id": meeting_id, "status": "queued"}


async def _create_from_audio(background_tasks, meeting_id, file, title, meeting_date, names,
                             keep_audio, summarize) -> None:
    ext = Path(file.filename).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise AppError("UNSUPPORTED_FORMAT", 415,
                       f"不支援的檔案格式「{ext or '無副檔名'}」，請上傳 mp3、m4a 或 wav")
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
    db.create_meeting(id=meeting_id, title=title, meeting_date=meeting_date, participants=names,
                      audio_path=str(dest), duration_sec=duration, input_type="audio",
                      keep_audio=keep_audio, want_summary=summarize)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)


async def _create_from_transcript(background_tasks, meeting_id, transcript_file, transcript_text,
                                  title, meeting_date, names, summarize) -> None:
    limit = config.MAX_TRANSCRIPT_KB * 1024
    filename = None
    if _present(transcript_file):
        filename = transcript_file.filename
        ext = Path(filename).suffix.lower()
        if ext not in config.TRANSCRIPT_EXTENSIONS:
            raise AppError("UNSUPPORTED_FORMAT", 415, f"逐字稿檔案格式「{ext or '無副檔名'}」不支援，請使用 .txt、.srt 或 .vtt")
        raw = await transcript_file.read(limit + 1)
    else:
        raw = (transcript_text or "").encode("utf-8")
    if len(raw) > limit:
        raise AppError("FILE_TOO_LARGE", 413, f"逐字稿超過 {config.MAX_TRANSCRIPT_KB // 1024} MB 上限")
    try:
        text = transcript_import.decode_bytes(raw)
        parsed = transcript_import.parse_transcript(text, filename)
    except transcript_import.TranscriptDecodeError as e:
        raise AppError("VALIDATION_ERROR", 422, str(e)) from None
    except transcript_import.TranscriptEmpty as e:
        raise AppError("TRANSCRIPT_EMPTY", 422, str(e)) from None
    db.create_meeting(id=meeting_id, title=title, meeting_date=meeting_date, participants=names,
                      audio_path="", duration_sec=parsed.duration_sec, input_type="transcript",
                      want_summary=summarize, has_timestamps=parsed.has_timestamps,
                      segments=parsed.segments)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)


# ---------- 讀取 ----------

def _require(meeting_id: str) -> dict:
    meeting = db.get_meeting(meeting_id)
    if meeting is None:
        raise AppError("NOT_FOUND", 404, "找不到這場會議")
    return meeting


@router.get("/meetings", response_model=MeetingList)
def list_meetings(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: str | None = Query(None),
):
    if status is not None and status not in STATUSES:
        raise AppError("VALIDATION_ERROR", 422, f"欄位 status 不合法：可用值為 {', '.join(STATUSES)}")
    items, total = db.list_meetings(limit=limit, offset=offset, status=status)
    return {"items": items, "total": total}


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: str):
    meeting = _require(meeting_id)
    path = meeting.pop("audio_path", "")
    meeting["audio_available"] = bool(path) and Path(path).exists()
    if meeting["status"] == "done":
        meeting.update(db.get_result(meeting_id))
    else:
        # 逐字稿先於摘要輸出：轉寫進行中、摘要中、失敗、僅轉寫完成時都帶出已有的逐字稿
        meeting["transcript"] = db.get_segments(meeting_id)
    return meeting


# ---------- 修改與刪除 ----------

def _require_idle(meeting: dict, action: str) -> None:
    if meeting["status"] in db.PROCESSING:
        raise AppError("INVALID_STATE", 409, f"會議處理中，無法{action}")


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


# ---------- 重試、摘要 ----------

@router.post("/meetings/{meeting_id}/retry", status_code=202, response_model=MeetingCreated)
def retry_meeting(meeting_id: str, background_tasks: BackgroundTasks):
    meeting = _require(meeting_id)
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
    meeting = _require(meeting_id)
    if meeting["status"] != "transcribed":
        raise AppError("INVALID_STATE", 409, "只有已完成逐字稿、尚未產生摘要的會議可以產生摘要")
    db.request_summary(meeting_id)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)
    return {"id": meeting_id, "status": "summarizing"}


# ---------- 待辦 ----------

@router.patch("/meetings/{meeting_id}/action-items/{item_id}", response_model=ActionItemOut)
def patch_action_item(meeting_id: str, item_id: int, body: ActionItemPatch):
    meeting = _require(meeting_id)
    if meeting["status"] != "done":
        raise AppError("INVALID_STATE", 409, "會議尚未完成")
    item = db.set_action_done(meeting_id, item_id, body.is_done)
    if item is None:
        raise AppError("NOT_FOUND", 404, "找不到這個待辦")
    return item


# ---------- 匯出與下載 ----------

@router.get("/meetings/{meeting_id}/export.md")
def export_markdown(meeting_id: str):
    meeting = _require(meeting_id)
    if meeting["status"] != "done":
        raise AppError("INVALID_STATE", 409, "會議尚未完成，無法匯出")
    md = export.build_markdown(meeting, db.get_result(meeting_id))
    return Response(md.encode("utf-8"), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": _disposition(export.export_filename(meeting), "export.md")})


def _transcript_segments(meeting_id: str) -> tuple[dict, list[dict]]:
    meeting = _require(meeting_id)
    segments = db.get_segments(meeting_id)
    if not segments:
        raise AppError("INVALID_STATE", 409, "逐字稿尚未產生")
    return meeting, segments


@router.get("/meetings/{meeting_id}/transcript.txt")
def download_transcript_txt(meeting_id: str, timestamps: bool = Query(True)):
    """逐字稿一產生即可下載（不必等摘要）；轉寫進行中下載到的是目前已完成的部分。"""
    meeting, segments = _transcript_segments(meeting_id)
    body = export.build_transcript_txt(segments, meeting["has_timestamps"], timestamps)
    return Response(body.encode("utf-8"), media_type="text/plain; charset=utf-8", headers={
        "Content-Disposition": _disposition(export.export_filename(meeting, "txt", "逐字稿"), "transcript.txt"),
        "X-Transcript-Complete": "true" if meeting["transcript_complete"] else "false",
    })


@router.get("/meetings/{meeting_id}/transcript.srt")
def download_transcript_srt(meeting_id: str):
    meeting, segments = _transcript_segments(meeting_id)
    if not meeting["has_timestamps"]:
        raise AppError("INVALID_STATE", 409, "這份逐字稿沒有時間戳記，無法匯出 SRT")
    return Response(export.build_srt(segments).encode("utf-8"), media_type="application/x-subrip; charset=utf-8",
                    headers={
                        "Content-Disposition": _disposition(export.export_filename(meeting, "srt", "逐字稿"), "transcript.srt"),
                        "X-Transcript-Complete": "true" if meeting["transcript_complete"] else "false",
                    })


@router.get("/health")
def health():
    return {
        "status": "ok",
        "version": config.VERSION,
        "llm_configured": bool(config.GEMINI_API_KEY),
        "stt_provider": "gemini",
        "stt_model": config.stt_model(),
        "summary_model": config.GEMINI_MODEL,
    }
