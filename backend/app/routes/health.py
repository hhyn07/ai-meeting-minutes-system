"""服務狀態。"""
from fastapi import APIRouter

from .. import config

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {
        "status": "ok",
        "version": config.VERSION,
        "llm_configured": bool(config.GEMINI_API_KEY),
        "fake_llm": config.FAKE_LLM,          # true＝開發開關開啟，結果是固定樣本，不是真的 AI 輸出
        "stt_provider": "gemini",
        "stt_model": config.stt_model(),
        "summary_model": config.GEMINI_MODEL,
    }
