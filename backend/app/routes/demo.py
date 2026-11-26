"""M06 示範模式：`POST /api/demo` 載入一場示範會議；`GET /api/demo` 讓前端知道要不要顯示「載入示範會議」。

| 方法與路徑 | 成功 | 失敗 |
|---|---|---|
| `GET /api/demo` | 200 `{"enabled": bool}`（DEMO_MODE 的值；永遠可呼叫） | — |
| `POST /api/demo` | 201 `{"id", "status": "done"}`；每次都是一場全新的會議 | 403 `DEMO_DISABLED`（DEMO_MODE 沒開）、500 `DEMO_UNAVAILABLE`（內建示範資料無法載入） |

`DEMO_DISABLED`、`DEMO_UNAVAILABLE` 是 M06 新增的錯誤代碼（K10：寫在模組卡，沒有改動既有代碼的語意）。
路徑放在 `/api/demo`，不在 `/api/meetings/<固定字>` 之下（會被 `/api/meetings/{id}` 搶先比對）。

不呼叫 Gemini、不需要金鑰；沒有請求內容（body 一律忽略）。取得資料範圍用 `deps.scope()`（K3），這樣 M17 登入啟用後，
示範會議自動屬於載入的人，不必回頭改這裡。
"""
import logging

from fastapi import APIRouter

from .. import deps
from ..errors import AppError
from ..schemas import MeetingCreated
from ..services import demo

log = logging.getLogger("app.demo")

router = APIRouter(prefix="/api")


@router.get("/demo")
def demo_status():
    return {"enabled": demo.enabled()}


@router.post("/demo", status_code=201, response_model=MeetingCreated)
def load_demo_meeting():
    if not demo.enabled():
        raise AppError("DEMO_DISABLED", 403, "示範模式未啟用：請在 .env 設定 DEMO_MODE=true 並重新啟動服務")
    try:
        meeting_id = demo.load_demo(owner_id=deps.scope().owner_id)
    except demo.DemoUnavailable as e:
        log.error("示範資料無法載入：%s", e)
        raise AppError("DEMO_UNAVAILABLE", 500, "示範資料無法載入，請確認 app/demo/demo_meeting.json 完整") from None
    return {"id": meeting_id, "status": "done"}
