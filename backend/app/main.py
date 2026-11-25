import importlib
import logging
import pkgutil
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from . import baseline, config, db, errors, plugins, routes
from .services import maintenance

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()                      # 套用資料庫遷移（P0 的舊資料庫會自動升級並保留資料）
    fixed = db.repair_interrupted()   # 重啟會中斷背景任務：重新產生中斷→回到 done（內容不動）；其餘→failed 可重試
    if fixed:
        log.warning("啟動時修復了 %d 場被中斷的會議（重新產生中斷的回到 done，其餘標記為 failed）", fixed)
    removed = maintenance.cleanup_orphans()
    if removed:
        log.info("已清除 %d 個殘留檔案", removed)
    if config.FAKE_LLM:
        log.warning("FAKE_LLM 已開啟：語音轉文字與摘要都不呼叫 Gemini，回傳 app/samples/ 的固定內容（僅供開發與示範）")
    elif not config.GEMINI_API_KEY:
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


def load_plugins() -> list[str]:
    """自動匯入 app/plugins/ 下所有模組（依檔名排序；底線開頭不匯入），讓它們登記擴充點。

    匯入失敗只記錄日誌並略過（S0A-004）：選做模組壞掉不應讓整個服務起不來。回傳成功匯入的名稱。
    """
    loaded = []
    for info in sorted(pkgutil.iter_modules(plugins.__path__), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        try:
            importlib.import_module(f"{plugins.__name__}.{info.name}")
        except Exception as e:  # noqa: BLE001
            log.error("外掛 %s 匯入失敗（%s），已略過", info.name, type(e).__name__)
            continue
        loaded.append(info.name)
    return loaded


def create_app() -> FastAPI:
    """建立應用：基線登記 → 外掛登記 → 掛載路由。新模組只要新增檔案，不必修改這裡。"""
    application = FastAPI(title="AI 會議記錄系統", version=config.VERSION, lifespan=lifespan)
    errors.register(application)
    baseline.register()
    load_plugins()
    include_route_modules(application)
    return application


app = create_app()
