"""FAKE_LLM 開發開關（S0-A PR 5a，規格書 v1.1 §3.2）：不呼叫 Gemini，改用 app/samples/ 的固定內容。

config.FAKE_LLM 為真時：
- stt.transcribe_chunk() 回傳 stt_items()（每段音訊都是同一組句子，由 stt.build_segments 依字數均分時間）
- llm.summarize() 回傳 summary_output()
- pipeline 不檢查金鑰；/api/health 顯示 fake_llm: true

只供開發與示範，不得當作真實結果。本模組只讀樣本，不匯入 stt／llm（避免循環匯入）。
"""
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..schemas import LLMOutput, STTSegment

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "samples" / "fake_meeting.json"


@lru_cache(maxsize=1)
def _sample() -> dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def stt_items() -> list[STTSegment]:
    """語音轉文字的固定結果。start 留空＝沒有可用時間，build_segments 會依字數把句子均分到這段音訊上。"""
    return [STTSegment(start="", text=t) for t in _sample()["transcript"]]


def summary_output() -> LLMOutput:
    """摘要的固定結果（與真實 Gemini 輸出經過同一個 schema 驗證）。"""
    return LLMOutput.model_validate(_sample()["summary"])
