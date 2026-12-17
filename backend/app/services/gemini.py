"""Gemini 共用層：金鑰檢查、用戶端、錯誤分類（H-5）與退避重試。

語音轉文字（stt.py）與摘要（llm.py）都經由這裡呼叫，錯誤處理一致。
錯誤訊息只描述狀態碼與設定問題，不得夾帶逐字稿或摘要內容（H-7）。
"""
import logging
import re
import time
from typing import Any, Callable, TypeVar

from .. import config

log = logging.getLogger(__name__)

T = TypeVar("T")

DEFAULT_BACKOFF = (2.0, 5.0)        # 暫時性錯誤：退避 2 秒、5 秒後各重試一次
STT_BACKOFF = (5.0, 15.0, 30.0)     # 音訊請求較重，速率限制時多等一下


class GeminiError(Exception):
    """已整理成給使用者看的訊息（繁體中文）。"""


def require_key() -> None:
    if not config.GEMINI_API_KEY:
        raise GeminiError(config.KEY_MISSING_MESSAGE)


def make_client(timeout_sec: float | None = None):
    from google import genai  # 延遲匯入：沒裝套件時其他功能與測試仍可用
    from google.genai import types

    t = config.GEMINI_TIMEOUT_SEC if timeout_sec is None else timeout_sec
    opts: dict[str, Any] = {"timeout": int(t * 1000),                 # 單位：毫秒
                            "api_version": config.GEMINI_API_VERSION}  # 明確指定，見 config.GEMINI_API_VERSION
    if config.GEMINI_BASE_URL:
        opts["base_url"] = config.GEMINI_BASE_URL
    return genai.Client(api_key=config.GEMINI_API_KEY, http_options=types.HttpOptions(**opts))


def generation_kwargs() -> dict[str, Any]:
    """只有明確設定時才覆寫模型預設值：GEMINI_TEMPERATURE（Hydrogen 會忽略）、GEMINI_THINKING_LEVEL。"""
    kw: dict[str, Any] = {}
    if config.GEMINI_TEMPERATURE is not None:
        kw["temperature"] = config.GEMINI_TEMPERATURE
    if config.GEMINI_THINKING_LEVEL:
        from google.genai import types   # 延遲匯入：沒設定時不需要套件

        kw["thinking_config"] = types.ThinkingConfig(thinking_level=config.GEMINI_THINKING_LEVEL.upper())
    return kw


def status_code(exc: Exception) -> int | None:
    for attr in ("code", "status_code"):
        v = getattr(exc, attr, None)
        if isinstance(v, int) and not isinstance(v, bool):
            return v
    return None


# 這幾種是程式或 SDK 版本不相容造成的錯誤，重試不會變好（先前會被當成暫時性錯誤白等 50 秒，還佔著轉寫鎖）
_PROGRAMMING_ERRORS = (TypeError, AttributeError, ImportError, KeyError, ValueError)


def is_transient(exc: Exception) -> bool:
    """429、408、5xx 與沒有 HTTP 狀態碼的連線／逾時錯誤可重試；其餘 4xx 與程式／版本錯誤不重試。"""
    if isinstance(exc, _PROGRAMMING_ERRORS):
        return False
    code = status_code(exc)
    if code is None:
        return True
    return code in (408, 429) or code >= 500


def _server_message(exc: Exception) -> str:
    msg = getattr(exc, "message", None) or str(exc)
    return re.sub(r"\s+", " ", str(msg)).strip()[:150]


def raw_message(exc: Exception, limit: int = 500) -> str:
    """伺服器回傳的原始訊息（只含狀態與設定問題，不含我們送出的內容；長度受限）。"""
    msg = getattr(exc, "message", None) or str(exc)
    return re.sub(r"\s+", " ", str(msg)).strip()[:limit]


def describe(exc: Exception) -> str:
    code = status_code(exc)
    if code in (401, 403):
        return f"Gemini 金鑰無效或沒有權限（HTTP {code}），請檢查 GEMINI_API_KEY 與該金鑰可使用的 API／模型"
    if code == 400:
        return f"Gemini 拒絕了請求（HTTP 400）：{_server_message(exc)}。請檢查金鑰、模型名稱與音訊格式"
    if code == 404:
        return (f"Gemini 回 404（找不到資源）：{_server_message(exc)}。可能原因：模型名稱不存在或此金鑰不可用"
                f"（GEMINI_MODEL／GEMINI_STT_MODEL），或 API 版本不對（目前 GEMINI_API_VERSION={config.GEMINI_API_VERSION}；"
                "gemini-transcribe-1 需要 v1beta）")
    if code == 429:
        return "Gemini 額度或速率已達上限（HTTP 429），請稍後再按重試，或確認方案額度"
    if isinstance(exc, (TypeError, AttributeError, ImportError)):
        return (f"程式與 google-genai 套件版本不相容：{type(exc).__name__}（{_server_message(exc)}）。"
                "請執行 pip install -U \"google-genai>=2.34.0\"；Docker 請用 docker compose build --no-cache backend")
    return f"呼叫 Gemini 失敗：{type(exc).__name__}（{_server_message(exc)}）"[:300]


def call_with_backoff(fn: Callable[[], T], *, backoffs: tuple[float, ...] = DEFAULT_BACKOFF, label: str = "") -> T:
    """呼叫 fn；暫時性錯誤退避後重試，非暫時性錯誤（401／403／400／404…）立即失敗。"""
    attempt = 0
    while True:
        try:
            return fn()
        except GeminiError:
            raise
        except Exception as e:  # noqa: BLE001 — 函式庫的例外型別因版本而異，統一分類
            if attempt >= len(backoffs) or not is_transient(e):
                msg = describe(e)
                # 這裡一定要印到終端機：錯誤原本只寫進資料庫，終端機看不到任何東西
                log.error("Gemini 呼叫失敗%s：%s | 原始例外：%s HTTP=%s 訊息=%s",
                          f"（{label}）" if label else "", msg, type(e).__name__, status_code(e), raw_message(e),
                          exc_info=log.isEnabledFor(logging.DEBUG))
                raise GeminiError(msg) from e
            wait = backoffs[attempt]
            log.warning("Gemini 暫時性錯誤%s（%s：%s），%.0f 秒後重試（%d/%d）",
                        f"（{label}）" if label else "", status_code(e) or type(e).__name__, raw_message(e, 200),
                        wait, attempt + 1, len(backoffs))
            time.sleep(wait)
            attempt += 1


def response_text(resp: Any) -> str:
    """取出回應文字；被截斷或沒有內容時丟 GeminiError。"""
    text = getattr(resp, "text", None)
    cands = getattr(resp, "candidates", None) or []
    reason = str(getattr(cands[0], "finish_reason", "")) if cands else ""
    if "MAX_TOKENS" in reason:
        raise GeminiError("Gemini 輸出被截斷（達到輸出上限）；音訊請調小 STT_CHUNK_MIN，或改用輸出上限較高的模型")
    if not text:
        raise GeminiError("Gemini 沒有回傳內容（可能被安全機制擋下，或內容無法處理）")
    return text
