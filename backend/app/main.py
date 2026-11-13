import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import config, db, errors
from .routes import meetings
from .services import maintenance

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()                      # 套用資料庫遷移（P0 的舊資料庫會自動升級並保留資料）
    fixed = db.repair_interrupted()   # 重啟會中斷背景任務：改為 failed，使用者可按重試
    if fixed:
        log.warning("啟動時將 %d 場被中斷的會議標記為 failed", fixed)
    removed = maintenance.cleanup_orphans()
    if removed:
        log.info("已清除 %d 個殘留檔案", removed)
    if not config.GEMINI_API_KEY:
        log.warning("未設定 GEMINI_API_KEY：語音轉文字與摘要都無法執行（/api/health 的 llm_configured 為 false）")
    yield


app = FastAPI(title="AI 會議記錄系統", version=config.VERSION, lifespan=lifespan)
errors.register(app)
app.include_router(meetings.router)
