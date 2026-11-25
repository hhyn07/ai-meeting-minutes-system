"""會議的建立與讀取（列表、單場）。"""
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, Form, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool

from .. import config, db, deps, hooks
from ..db import regenerate as regen_store
from ..errors import AppError
from ..schemas import MeetingCreated, MeetingList, MeetingOut
from ..services import audio, pipeline, transcript_import
from ..deps import require_meeting
from ._shared import DEFAULT_TEMPLATE, check_date, check_participants, check_template, check_title

router = APIRouter(prefix="/api")

CHUNK = 1024 * 1024
STATUSES = ("queued", "transcribing", "summarizing", "transcribed", "done", "failed")


def _present(upload: UploadFile | None) -> bool:
    return upload is not None and bool(upload.filename)


# Starlette 預設每個「非檔案」表單欄位上限 1 MB，比逐字稿上限（MAX_TRANSCRIPT_KB，預設 2 MB）小，
# 1～2 MB 的貼上逐字稿會在進到下方的大小檢查前就被擋成 400（BL-001）。
# 上限放寬到 3 倍：urlencoded 送出時每個非 ASCII 位元組會變成 %XX（3 個位元組），
# 3 倍可確保任何「解碼後不超過上限」的逐字稿都能進來，超過上限者由 _create_from_transcript 回 413。
TRANSCRIPT_FIELD_LIMIT = 3 * config.MAX_TRANSCRIPT_KB * 1024 + 1024


# ---------- 建立 ----------

@router.post("/meetings", status_code=201, response_model=MeetingCreated,
             form_limits={"max_part_size": TRANSCRIPT_FIELD_LIMIT})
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
    template: str | None = Form(None),
):
    """音檔、逐字稿檔案、貼上的逐字稿三者擇一。template 為會議類型模板 id，沒填＝general（K1）。"""
    has_audio, has_tfile = _present(file), _present(transcript_file)
    has_text = bool(transcript_text and transcript_text.strip())
    if has_audio + has_tfile + has_text != 1:
        raise AppError("VALIDATION_ERROR", 422, "請在音檔、逐字稿檔案、貼上逐字稿三者中擇一提供")

    if db.count_queued() >= config.MAX_QUEUED:
        raise AppError("QUEUE_FULL", 429, f"排隊中的會議已達 {config.MAX_QUEUED} 場上限，請稍後再試")

    source_name = (file.filename if has_audio else transcript_file.filename if has_tfile else "") or ""
    if title is None:
        title = Path(source_name).stem or f"逐字稿 {date.today().isoformat()}"
    title = check_title(title)
    meeting_date = check_date(meeting_date)
    names = check_participants(participants)
    template = check_template(template if template and template.strip() else DEFAULT_TEMPLATE)
    meeting_id = str(uuid.uuid4())

    if has_audio:
        await _create_from_audio(background_tasks, meeting_id, file, title, meeting_date, names,
                                 keep_audio, summarize, template)
    else:
        await _create_from_transcript(background_tasks, meeting_id, transcript_file, transcript_text,
                                      title, meeting_date, names, summarize, template)
    return {"id": meeting_id, "status": "queued"}


async def _create_from_audio(background_tasks, meeting_id, file, title, meeting_date, names,
                             keep_audio, summarize, template) -> None:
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
                      keep_audio=keep_audio, want_summary=summarize, template=template)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)


async def _create_from_transcript(background_tasks, meeting_id, transcript_file, transcript_text,
                                  title, meeting_date, names, summarize, template) -> None:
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
                      segments=parsed.segments, template=template)
    background_tasks.add_task(pipeline.run_meeting, meeting_id)


# ---------- 讀取 ----------

@router.get("/meetings", response_model=MeetingList)
def list_meetings(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: str | None = Query(None),
):
    if status is not None and status not in STATUSES:
        raise AppError("VALIDATION_ERROR", 422, f"欄位 status 不合法：可用值為 {', '.join(STATUSES)}")
    extra = hooks.build_meeting_filters(dict(request.query_params))   # K2 register_meeting_filter
    items, total = db.list_meetings(limit=limit, offset=offset, status=status,
                                    owner_id=deps.scope().owner_id,   # 跨會議查詢必須帶範圍（K3）；以 deps.scope() 呼叫，M17 替換後立即生效（S0A-008）
                                    extra=extra)
    return {"items": items, "total": total}


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: str):
    meeting = require_meeting(meeting_id)
    path = meeting.pop("audio_path", "")
    meeting["audio_available"] = bool(path) and Path(path).exists()
    # 重新生成期間（summarizing 且已有摘要列，K7）仍回傳既有結果，畫面上的內容不會消失（O-4，M05）
    if meeting["status"] == "done" or (meeting["status"] == "summarizing" and regen_store.has_summary(meeting_id)):
        meeting.update(db.get_result(meeting_id))
    else:
        # 逐字稿先於摘要輸出：轉寫進行中、摘要中、失敗、僅轉寫完成時都帶出已有的逐字稿
        meeting["transcript"] = db.get_segments(meeting_id)
    added = hooks.run_meeting_views(meeting)                          # K2 add_meeting_view
    # MeetingOut 允許額外欄位（給擴充點用），所以只放「宣告過的欄位＋擴充點新增的欄位」，
    # 避免 owner_id、is_demo 等資料庫欄位漏進回應。
    return {k: v for k, v in meeting.items() if k in MeetingOut.model_fields or k in added}
