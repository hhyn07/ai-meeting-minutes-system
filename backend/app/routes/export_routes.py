"""匯出（Markdown）與逐字稿下載（.txt、.srt）。"""
from urllib.parse import quote

from fastapi import APIRouter, Query
from fastapi.responses import Response

from .. import db
from ..errors import AppError
from ..services import export
from ..deps import require_meeting

router = APIRouter(prefix="/api")


def _disposition(name: str, fallback: str) -> str:
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name)}"


@router.get("/meetings/{meeting_id}/export.md")
def export_markdown(meeting_id: str):
    meeting = require_meeting(meeting_id)
    if meeting["status"] != "done":
        raise AppError("INVALID_STATE", 409, "會議尚未完成，無法匯出")
    md = export.build_markdown(meeting, db.get_result(meeting_id))
    return Response(md.encode("utf-8"), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": _disposition(export.export_filename(meeting), "export.md")})


def _transcript_segments(meeting_id: str) -> tuple[dict, list[dict]]:
    meeting = require_meeting(meeting_id)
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
