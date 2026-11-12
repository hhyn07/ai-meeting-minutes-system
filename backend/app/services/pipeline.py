"""狀態機與重試：queued → transcribing → summarizing → done；出錯 → failed。"""
import logging
from pathlib import Path

from .. import config, db
from . import audio, llm, stt

log = logging.getLogger(__name__)


class StageError(Exception):
    def __init__(self, stage: str, message: str):
        super().__init__(message)
        self.stage = stage
        self.message = message


def _short(e: Exception) -> str:
    return f"{type(e).__name__}: {e}"[:500]


def _transcribe(meeting: dict) -> None:
    mid = meeting["id"]
    wav = config.tmp_dir() / f"{mid}.wav"
    try:
        # 1. 取得轉寫執行權；取得後才轉為 transcribing（等待期間維持 queued）
        with stt.TRANSCRIBE_LOCK:
            db.set_status(mid, "transcribing", clear_error=True)
            # 2. ffprobe 取長度並檢查上限
            duration = audio.probe_duration(Path(meeting["audio_path"]))
            if duration > config.MAX_DURATION_MIN * 60:
                raise StageError("transcribing", f"音檔超過 {config.MAX_DURATION_MIN} 分鐘上限")
            db.set_status(mid, "transcribing", duration_sec=duration)
            # 3. ffmpeg 轉 16 kHz 單聲道 wav
            audio.to_wav_16k_mono(Path(meeting["audio_path"]), wav)
            # 4~5. faster-whisper 轉寫，轉繁體並整理時間戳記
            segments = stt.transcribe(wav)
        # 7. 沒有任何有效 segment → 失敗
        if not segments:
            raise StageError("transcribing", config.NO_SPEECH_MESSAGE)
        # 6. 同一個交易內寫入 transcript_segments
        db.replace_segments(mid, segments)
    except StageError:
        raise
    except Exception as e:
        log.exception("轉寫失敗 %s", mid)
        raise StageError("transcribing", _short(e)) from e
    finally:
        wav.unlink(missing_ok=True)  # 刪除暫存 wav，保留原始音檔


def _summarize(meeting: dict) -> None:
    mid = meeting["id"]
    try:
        db.set_status(mid, "summarizing", clear_error=True)
        segments = db.get_segments(mid)
        out = llm.summarize(llm.build_transcript_text(segments))
        db.save_summary(
            mid,
            out.overview,
            out.key_points,
            [a.model_dump() for a in out.action_items],
            [d.model_dump() for d in out.decisions],
        )
    except Exception as e:
        log.exception("摘要失敗 %s", mid)
        msg = str(e) if isinstance(e, llm.LLMError) else _short(e)
        raise StageError("summarizing", msg[:500]) from e


def run_meeting(meeting_id: str) -> None:
    """背景任務入口。已有逐字稿時跳過轉寫，直接摘要（重試時不重新轉寫）。"""
    try:
        meeting = db.get_meeting(meeting_id)
        if meeting is None:
            return
        if db.count_segments(meeting_id) == 0:
            _transcribe(meeting)
        _summarize(meeting)
    except StageError as e:
        db.fail_meeting(meeting_id, e.stage, e.message)
    except Exception as e:  # 保底，避免狀態卡在處理中
        log.exception("未預期錯誤 %s", meeting_id)
        db.fail_meeting(meeting_id, "transcribing", _short(e))


def prepare_retry(meeting: dict) -> None:
    """依 failed_stage 清掉舊資料，並把狀態設回 queued。呼叫端再啟動 run_meeting。"""
    mid = meeting["id"]
    if meeting["failed_stage"] == "summarizing" and db.count_segments(mid) > 0:
        db.clear_summary(mid)
    else:
        db.clear_transcript(mid)
        db.clear_summary(mid)
    db.set_status(mid, "queued", clear_error=True)
