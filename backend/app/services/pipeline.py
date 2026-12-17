"""狀態機與重試。

queued → transcribing → summarizing → done；逐字稿完成後若使用者不要摘要則停在 transcribed。
出錯 → failed（記錄失敗階段，已寫入的逐字稿一律保留）。

逐字稿優先：音檔每轉完一段（約 STT_CHUNK_MIN 分鐘）就立刻寫入資料庫，
結果頁輪詢時即可顯示與下載，不等整份轉完，更不等摘要。
"""
import logging
import shutil
from pathlib import Path

from .. import config, db
from ..db import regenerate as regen_store
from . import audio, gemini, llm, postprocess, regenerate, stt

log = logging.getLogger(__name__)


class StageError(Exception):
    def __init__(self, stage: str, message: str):
        super().__init__(message)
        self.stage = stage
        self.message = message


def _short(e: Exception) -> str:
    return f"{type(e).__name__}: {e}"[:500]


def _where(e: BaseException) -> str:
    """例外最後發生的檔名與行號（不含例外訊息，避免日誌夾帶逐字稿內容，H-7）。"""
    tb = e.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}" if tb else "?"


def _stt_hint(meeting: dict) -> str:
    parts = [f"會議主題：{meeting['title']}"]
    if meeting["participants"]:
        parts.append("與會者：" + "、".join(meeting["participants"]))
    return "；".join(parts)


def _transcribe(meeting: dict) -> None:
    """音檔 → 逐字稿。已完成的段落保留，重試時從中斷的那一段接續。"""
    mid = meeting["id"]
    src = Path(meeting["audio_path"]) if meeting["audio_path"] else None
    work = config.tmp_dir() / mid
    try:
        # 取得轉寫執行權；取得後才轉為 transcribing（等待期間維持 queued）
        with stt.TRANSCRIBE_LOCK:
            db.set_status(mid, "transcribing", clear_error=True)
            if src is None or not src.exists():
                raise StageError("transcribing", "找不到音檔，無法轉寫（音檔可能已被刪除）")
            duration = audio.probe_duration(src)
            if duration > config.MAX_DURATION_MIN * 60:
                raise StageError("transcribing", f"音檔超過 {config.MAX_DURATION_MIN} 分鐘上限")
            chunks = audio.encode_chunks(src, work, config.STT_CHUNK_MIN * 60)
            cur = db.get_meeting(mid)
            done = cur["chunks_done"]
            if done and cur["chunks_total"] != len(chunks):
                db.clear_transcript(mid)   # 切段方式變了，無法接續，重頭來
                done = 0
            db.set_chunks(mid, total=len(chunks), duration_sec=duration)
            hint = _stt_hint(meeting)
            for i, ch in enumerate(chunks):
                if i < done:
                    continue
                segments = stt.transcribe_chunk(ch.path, ch.offset, ch.duration, hint)
                db.append_segments(mid, segments, chunks_done=i + 1)   # 立刻可在畫面上看到
        if db.count_segments(mid) == 0:
            raise StageError("transcribing", config.NO_SPEECH_MESSAGE)
    except StageError:
        raise
    except gemini.GeminiError as e:
        raise StageError("transcribing", str(e)[:500]) from e
    except Exception as e:  # noqa: BLE001
        log.exception("轉寫失敗 %s", mid)
        raise StageError("transcribing", _short(e)) from e
    finally:
        shutil.rmtree(work, ignore_errors=True)   # 刪除暫存的 mp3 分段，保留原始音檔


def _summarize(meeting: dict) -> None:
    mid = meeting["id"]
    try:
        db.set_status(mid, "summarizing", clear_error=True)
        segments = db.get_segments(mid)
        # 摘要策略 → 後處理鏈 → 伺服器端來源回填（K2；沒有任何外掛時行為與 v0.3 相同）
        out, actions, decisions = postprocess.summarize(meeting, segments)
        # 重點與待確認事項（M02）：來源同樣由伺服器回填（K5）；db.save_summary 還會再驗一次
        has_ts = meeting["has_timestamps"]
        db.save_summary(mid, out.overview, llm.resolve_text_sources(out.key_points, segments, has_ts),
                        actions, decisions,
                        open_questions=llm.resolve_text_sources(getattr(out, "open_questions", []), segments, has_ts))
    except gemini.GeminiError as e:
        log.warning("摘要失敗 %s：%s", mid, type(e).__name__)
        raise StageError("summarizing", str(e)[:500]) from e   # GeminiError 的訊息已整理過，不含內容
    except Exception as e:  # noqa: BLE001
        # 摘要策略與後處理可能來自模組，例外訊息可能夾帶逐字稿內容（H-7）：只記錄型別與發生位置
        log.error("摘要失敗 %s：%s（%s）", mid, type(e).__name__, _where(e))
        raise StageError("summarizing", f"摘要階段發生未預期的錯誤（{type(e).__name__}）") from e


def delete_audio_file(meeting_id: str, audio_path: str) -> None:
    if audio_path:
        Path(audio_path).unlink(missing_ok=True)
    db.mark_audio_deleted(meeting_id)


def _finish_audio_retention(mid: str) -> None:
    """keep_audio 為否：會議成功到達 done 或 transcribed 後刪除音檔（失敗時保留，確保可重試）。"""
    m = db.get_meeting(mid)
    if m and not m["keep_audio"] and m["audio_path"]:
        delete_audio_file(mid, m["audio_path"])


def _check_key(stage: str) -> None:
    if config.FAKE_LLM:          # 開發開關：不呼叫 Gemini，不需要金鑰
        return
    if not config.GEMINI_API_KEY:
        raise StageError(stage, config.KEY_MISSING_MESSAGE)


def run_meeting(meeting_id: str) -> None:
    """背景任務入口。逐字稿已完整時跳過轉寫（重試或逐字稿輸入）。"""
    try:
        meeting = db.get_meeting(meeting_id)
        if meeting is None:
            return
        needs_stt = not meeting["transcript_complete"]
        if not needs_stt and meeting["want_summary"] and regen_store.has_summary(meeting_id):
            # 已有摘要（例：舊版把「重新產生被中斷」標成 failed，使用者按了重試）：走重新生成的合併，
            # 不得用第一次生成的路徑覆蓋——那會把人工內容整批清掉（R-1）。失敗時回到 done、資料不動（K7）。
            db.set_status(meeting_id, "summarizing", clear_error=True)
            regenerate.run_regeneration(meeting_id)
            return
        # 啟動前先檢查金鑰：避免轉寫了數分鐘才在摘要階段發現沒設定
        if needs_stt:
            _check_key("transcribing")
        elif meeting["want_summary"]:
            _check_key("summarizing")

        if needs_stt:
            _transcribe(meeting)
            db.mark_transcript_complete(meeting_id, "summarizing" if meeting["want_summary"] else "transcribed")
            meeting = db.get_meeting(meeting_id)

        if meeting["want_summary"]:
            _check_key("summarizing")
            _summarize(meeting)
        else:
            db.set_status(meeting_id, "transcribed", clear_error=True)
        _finish_audio_retention(meeting_id)
    except StageError as e:
        # 失敗原因原本只寫進資料庫、畫面才看得到，終端機一片安靜；這裡一律印出（訊息與畫面上顯示的相同）
        log.error("會議 %s 在「%s」階段失敗：%s", meeting_id, e.stage, e.message)
        db.fail_meeting(meeting_id, e.stage, e.message)
    except Exception as e:  # noqa: BLE001 — 保底，避免狀態卡在處理中
        log.exception("未預期錯誤 %s", meeting_id)
        m = db.get_meeting(meeting_id)
        stage = "summarizing" if m and m["transcript_complete"] else "transcribing"
        log.error("會議 %s 在「%s」階段失敗：%s", meeting_id, stage, _short(e))
        db.fail_meeting(meeting_id, stage, _short(e))


def prepare_retry(meeting: dict) -> None:
    """把狀態設回 queued，呼叫端再啟動 run_meeting。

    逐字稿一律保留：已完整就只重跑摘要；轉寫中斷則從中斷的那一段接續。
    **已有摘要列時不得清除摘要、待辦、決議（R-1）**：其中可能有人工內容；run_meeting 看到已有摘要會走合併。
    """
    mid = meeting["id"]
    if not regen_store.has_summary(mid):
        db.clear_summary(mid)         # 沒有摘要列＝沒有人工內容，只是清掉殘留
    db.set_status(mid, "queued", clear_error=True)
