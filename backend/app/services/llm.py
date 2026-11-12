"""Gemini 呼叫（JSON schema 結構化輸出）與 Pydantic 驗證。"""
import logging
import re
import time
from typing import Any, Iterable

from pydantic import ValidationError

from .. import config
from ..schemas import LLMOutput
from ..utils import fmt_ts

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是會議記錄整理助手。使用者會提供一份會議逐字稿，每行格式為「[mm:ss] 文字」，mm:ss 是該句在音檔中的時間。
請輸出 JSON，欄位如下：
- overview：一段話總結，繁體中文。
- key_points：3 到 7 點重點（字串陣列），繁體中文。
- action_items：待辦陣列，每項含 owner（字串）、task（字串）、due（字串或 null）、source_sec（數字，秒）。
- decisions：決議陣列，每項含 content（字串）、source_sec（數字，秒）。

規則：
1. 只能依據逐字稿內容，不得捏造事實、負責人或期限。
2. 原文沒提負責人，owner 填「未指定」；沒提期限，due 填 null。
3. 逐字稿可能有錯字或同音字誤判（語音辨識在人名、專有名詞上尤其常見），要能容錯，但不要自行改寫專有名詞。
4. source_sec 取該項目最早出現處的秒數（把 [mm:ss] 換算成秒）。
5. 待辦只收有人要去做的行動；決議只收明確拍板的結論，討論中的提議不算決議。
6. 沒有待辦或決議時回傳空陣列，不要硬湊。
7. 所有輸出使用繁體中文。"""

MAX_API_RETRIES = 2          # 網路或暫時性錯誤：退避後重試 2 次
BACKOFF_SECONDS = (2.0, 5.0)


class LLMError(Exception):
    pass


def build_transcript_text(segments: Iterable[dict[str, Any]]) -> str:
    return "\n".join(f"[{fmt_ts(s['start_sec'])}] {s['text']}" for s in segments)


def _is_transient(exc: Exception) -> bool:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code == 429 or code >= 500
    # 沒有 HTTP 狀態碼（連線中斷、逾時等）視為暫時性
    return True


def _call_gemini(prompt: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    resp = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=LLMOutput,
            temperature=0.2,
        ),
    )
    text = resp.text
    if not text:
        raise LLMError("Gemini 沒有回傳內容")
    return text


def _call_with_backoff(prompt: str) -> str:
    attempt = 0
    while True:
        try:
            return _call_gemini(prompt)
        except LLMError:
            raise
        except Exception as e:
            if attempt >= MAX_API_RETRIES or not _is_transient(e):
                raise LLMError(f"呼叫 Gemini 失敗：{type(e).__name__}: {e}") from e
            wait = BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]
            log.warning("Gemini 暫時性錯誤，%.0f 秒後重試（%d/%d）：%s",
                        wait, attempt + 1, MAX_API_RETRIES, e)
            time.sleep(wait)
            attempt += 1


def _strip_fence(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    return m.group(1) if m else text


def summarize(transcript_text: str) -> LLMOutput:
    """逐字稿 → 結構化結果。驗證不合格時附上錯誤訊息自動重試 1 次。"""
    if not config.GEMINI_API_KEY:
        raise LLMError("未設定 GEMINI_API_KEY")
    prompt = f"以下是會議逐字稿：\n\n{transcript_text}"
    last_err = ""
    for attempt in range(2):
        text = _call_with_backoff(prompt if not last_err else
                                  f"{prompt}\n\n上一次輸出未通過格式驗證：{last_err}\n請修正後重新輸出完整 JSON。")
        try:
            return LLMOutput.model_validate_json(_strip_fence(text))
        except ValidationError as e:
            last_err = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())[:600]
            log.warning("LLM 輸出驗證失敗（第 %d 次）：%s", attempt + 1, last_err)
    raise LLMError(f"Gemini 輸出格式不合格：{last_err}")
