"""M03 音檔串流：GET／HEAD /api/meetings/{id}/audio（支援單一 Range，供播放器拖曳進度）。

刪除音檔（DELETE 同一個路徑）仍在 routes/meetings_manage.py，這裡只新增讀取。
取得會議一律走 deps.require_meeting()（K3），不在範圍內的會議與不存在一樣回 404。
"""
import logging
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import Response

from .. import config
from ..deps import require_meeting
from ..errors import AppError
from ..services import rangefile

log = logging.getLogger("app.audio")

router = APIRouter(prefix="/api")

NO_AUDIO = "這場會議沒有可播放的音檔（音檔已刪除，或會議是以逐字稿建立的）"


def audio_file_of(meeting: dict) -> Path:
    """會議的音檔路徑；沒有音檔、檔案不存在、或路徑不在音檔資料夾內一律丟 404（不透露原因與路徑）。"""
    raw = meeting.get("audio_path") or ""
    if meeting.get("input_type") != "audio" or not raw:
        raise AppError("NOT_FOUND", 404, NO_AUDIO)
    path = Path(raw)
    try:
        inside = path.resolve().is_relative_to(config.audio_dir().resolve())
    except OSError:
        inside = False
    if not inside:
        log.warning("音檔路徑不在音檔資料夾內，已拒絕串流（會議 %s）", meeting.get("id"))
        raise AppError("NOT_FOUND", 404, NO_AUDIO)
    if not path.is_file():
        raise AppError("NOT_FOUND", 404, NO_AUDIO)
    return path


@router.api_route("/meetings/{meeting_id}/audio", methods=["GET", "HEAD"], response_class=Response,
                  responses={200: {"content": {"audio/*": {}}}, 206: {"content": {"audio/*": {}}}, 416: {}})
def stream_audio(meeting_id: str, request: Request):
    """200＝整份、206＝Range、416＝範圍無效；音檔不存在 404。處理中的會議也可以播（音檔在轉寫前就已存在）。"""
    meeting = require_meeting(meeting_id)
    path = audio_file_of(meeting)
    try:
        return rangefile.serve_file(
            path, range_header=request.headers.get("range"), if_range=request.headers.get("if-range"),
            head=request.method == "HEAD")
    except FileNotFoundError:      # 檢查後、開啟前被刪除（競態）
        raise AppError("NOT_FOUND", 404, NO_AUDIO) from None
