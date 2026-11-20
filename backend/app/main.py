import importlib
import logging
import pkgutil
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from . import config, db, errors, routes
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


def include_route_modules(app: FastAPI) -> list[str]:
    """自動掛載 app/routes/ 下所有定義了 `router` 的模組（依檔名排序；底線開頭的檔案不掛載）。

    新模組只要新增 routes/<模組>.py 並定義 `router = APIRouter(...)`，不需要修改這個檔案。
    回傳已掛載的模組名稱（供測試與日誌使用）。
    """
    mounted = []
    for info in sorted(pkgutil.iter_modules(routes.__path__), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{routes.__name__}.{info.name}")
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            app.include_router(router)
            mounted.append(info.name)
    return mounted


app = FastAPI(title="AI 會議記錄系統", version=config.VERSION, lifespan=lifespan)
errors.register(app)
include_route_modules(app)
