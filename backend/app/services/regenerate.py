"""M05 重新生成與合併：請求解析、狀態判斷、過時判斷、背景執行（規格書 v1.1 §5.7、契約 K7）。

流程（POST /api/meetings/{id}/regenerate，路由在 routes/regenerate.py）：
    1. 狀態轉 summarizing（db/regenerate.begin_regeneration，原子）——此時 GET 仍回傳既有結果（O-4）
    2. 背景執行 run_regeneration：以目前逐字稿呼叫摘要策略與後處理鏈（與第一次生成同一條路，K2）
    3. 合併（db/regenerate.apply_regeneration，單一交易，規則在 services/merge.py）
    4. 成功 → done、generated_at 更新、error_message 清除；失敗 → 資料不動、回到 done、error_message 寫原因（K7）

本檔**不匯入 FastAPI／pydantic**（摘要流程在呼叫時才延遲匯入），所以請求解析、狀態判斷、過時判斷與
背景執行的邏輯都能單獨測試。錯誤訊息只含狀態與原因，不夾帶逐字稿或摘要內容（H-7）。
"""
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .. import config, db
from ..db import regenerate as store
from . import gemini, merge

log = logging.getLogger(__name__)

SUMMARIZE = Callable[[dict, list], tuple[Any, list, list]]


class RegenerateRefused(Exception):
    """請求不能受理。code／status／message 對應統一錯誤格式（K10，沿用既有代碼）。"""

    def __init__(self, code: str, status: int, message: str):
        super().__init__(message)
        self.code, self.status, self.message = code, status, message


class _Known(Exception):
    """已整理成給使用者看的失敗原因（不含內容）。"""


# ---------- 請求 ----------

def parse_request(body: Any) -> bool:
    """body：`{rewrite_summary?: boolean = false}`。沒有 body、null、{} 都是預設值；其他欄位或型別不對 → 422。

    驗證放在狀態檢查之後（404 → 409 → 422），與 M04 相同的順序，所以這裡接收原始 body 而不是 pydantic 模型。
    錯誤訊息不回顯欄位名稱（名稱是使用者輸入，H-7）。
    """
    if body is None:
        return False
    if not isinstance(body, dict):
        raise RegenerateRefused("VALIDATION_ERROR", 422, "請求內容必須是 JSON 物件")
    if set(body) - {"rewrite_summary"}:
        raise RegenerateRefused("VALIDATION_ERROR", 422, "請求含有不支援的欄位（可用：rewrite_summary）")
    value = body.get("rewrite_summary", False)
    if not isinstance(value, bool):
        raise RegenerateRefused("VALIDATION_ERROR", 422, "欄位 rewrite_summary 不合法：必須是 true 或 false")
    return value


def classify(status: str, has_summary: bool) -> str:
    """依目前狀態決定怎麼處理：

    - ``"regenerate"``：done 且有摘要 → 進入重新生成
    - ``"retry"``：failed 且沒有摘要列 → 等同 retry（走一般管線）
    - 其他（failed 但有摘要列、處理中、transcribed…）→ 409 INVALID_STATE
    """
    if status == "done" and has_summary:
        return "regenerate"
    if status == "failed" and not has_summary:
        return "retry"
    if status in db.PROCESSING:
        raise RegenerateRefused("INVALID_STATE", 409, "會議處理中，無法重新產生")
    if status == "failed":
        raise RegenerateRefused("INVALID_STATE", 409, "這場會議失敗時已有摘要內容，請改按「重試」")
    if status == "transcribed":
        raise RegenerateRefused("INVALID_STATE", 409, "這場會議還沒有摘要，請先「產生摘要」")
    raise RegenerateRefused("INVALID_STATE", 409, "這場會議目前沒有可重新產生的摘要")


def retry_blocker(meeting: dict) -> str | None:
    """「等同 retry」路徑的前置條件（與 POST /retry 相同）：回傳不能重試的原因，可以重試則為 None。"""
    if not meeting["transcript_complete"] and not (meeting["audio_path"] and Path(meeting["audio_path"]).exists()):
        return "音檔已不存在，無法重試轉寫"
    return None


# ---------- 過時判斷 ----------

def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)      # 沒有時區的視為 UTC（now_iso 都是 UTC）


def summary_stale(transcript_edited_at: Any, generated_at: Any) -> bool:
    """`transcript_edited_at > generated_at`；任一為空（或無法解析）視為 False（規格書 §5.7）。"""
    edited, generated = _parse(transcript_edited_at), _parse(generated_at)
    return edited is not None and generated is not None and edited > generated


def add_summary_stale(meeting: dict) -> None:
    """add_meeting_view（K2）：在 GET /meetings/{id} 加上 summary_stale 與 generated_at。唯讀、只加欄位。"""
    generated_at = store.get_generated_at(meeting["id"])
    meeting["summary_stale"] = summary_stale(meeting.get("transcript_edited_at"), generated_at)
    meeting["generated_at"] = generated_at


# ---------- 背景執行 ----------

def _planner(kind: str, old: list[dict], new: list[dict]) -> merge.MergePlan:
    return merge.plan_merge(old, new, text_key="task" if kind == "action" else "content",
                            threshold=config.MERGE_SIM_THRESHOLD)


def _text_dicts(items: Any) -> list[dict[str, Any]]:
    """LLMTextItem、{text, source_idx} 或字串 → [{text, source_idx}]；之後由資料層依 K5 回填 source_sec。"""
    out = []
    for it in items or []:
        if isinstance(it, str):
            text, idx = it, None
        elif isinstance(it, dict):
            text, idx = it.get("text"), it.get("source_idx")
        else:
            text, idx = getattr(it, "text", None), getattr(it, "source_idx", None)
        if isinstance(text, str) and text.strip():
            out.append({"text": text, "source_idx": idx})
    return out


def _default_summarize(meeting: dict, segments: list) -> tuple[Any, list, list]:
    from . import postprocess          # 延遲匯入：postprocess → llm → pydantic
    return postprocess.summarize(meeting, segments)


def _check_key() -> None:
    if config.FAKE_LLM:
        return
    if not config.GEMINI_API_KEY:
        raise _Known(config.KEY_MISSING_MESSAGE)


def _where(e: BaseException) -> str:
    """例外最後發生的檔名與行號（不含例外訊息，避免日誌夾帶逐字稿內容，H-7）。"""
    tb = e.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}" if tb else "?"


def run_regeneration(meeting_id: str, rewrite_summary: bool = False, *,
                     summarize: SUMMARIZE | None = None) -> bool:
    """背景任務入口：呼叫前狀態必須已是 summarizing 且有摘要列（begin_regeneration 或管線設定）。

    成功回傳 True。**任何**失敗都回傳 False，並且：既有資料完全不變、狀態回 done、error_message 寫入原因（K7）。
    本函式不丟例外（背景任務丟例外只會留在伺服器日誌，使用者看不到）。summarize 只供測試替換。
    """
    try:
        meeting = db.get_meeting(meeting_id)
        if meeting is None:
            return False
        _check_key()
        segments = db.get_segments(meeting_id)
        out, actions, decisions = (summarize or _default_summarize)(meeting, segments)
        stats = store.apply_regeneration(
            meeting_id, overview=out.overview, key_points=_text_dicts(out.key_points),
            open_questions=_text_dicts(getattr(out, "open_questions", [])),
            action_items=list(actions), decisions=list(decisions),
            rewrite_summary=rewrite_summary, planner=_planner)
        log.info("重新產生完成 %s：%s", meeting_id, stats)          # 只有數量（H-7）
        return True
    except store.NotRegenerable as e:
        # 處理期間會議被刪除，或狀態被別處改變：沒有可寫的東西，也不蓋掉別人的狀態
        log.warning("重新產生 %s 已無法套用（狀態：%s）", meeting_id, e.status)
        return False
    except Exception as e:  # noqa: BLE001 — 背景任務不得丟例外
        if isinstance(e, _Known):
            message = str(e)
        elif isinstance(e, gemini.GeminiError):
            message = str(e)[:500]                                  # 訊息已整理過，不含內容
            log.warning("重新產生失敗 %s：%s", meeting_id, type(e).__name__)
        else:
            # 摘要策略與後處理可能來自模組，例外訊息可能夾帶逐字稿內容（H-7）：只記錄型別與發生位置
            message = f"重新產生時發生未預期的錯誤（{type(e).__name__}）"
            log.error("重新產生失敗 %s：%s（%s）", meeting_id, type(e).__name__, _where(e))
        if not store.fail_regeneration(meeting_id, message):
            log.warning("重新產生失敗 %s，但會議已不在重新產生狀態，未寫入失敗原因", meeting_id)
        return False
