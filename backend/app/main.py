import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import db, errors
from .routes import meetings
from .services import stt

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    fixed = db.repair_interrupted()  # 重啟會中斷背景任務：改為 failed，使用者可按重試
    if fixed:
        log.warning("啟動時將 %d 場被中斷的會議標記為 failed", fixed)
    # 背景執行緒預載模型，不阻擋服務啟動
    threading.Thread(target=stt.preload, name="stt-preload", daemon=True).start()
    yield


app = FastAPI(title="AI 會議記錄系統 P0", version="0.2", lifespan=lifespan)
errors.register(app)
app.include_router(meetings.router)
