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
        "stt_provider": "gemini",
        "stt_model": config.stt_model(),
        "summary_model": config.GEMINI_MODEL,
    }
