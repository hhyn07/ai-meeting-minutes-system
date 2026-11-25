"""M05 重新生成：POST /api/meetings/{id}/regenerate（規格書 v1.1 §5.7）。

順序固定：404（會議不存在或不在範圍，K3）→ 409（狀態不允許）→ 422（body 驗證）。
body 因此以原始 JSON 接收（與 M04 相同：FastAPI 會在進入路由函式「之前」驗證 pydantic 模型，
使處理中的會議收到格式錯誤的 body 時回 422 而不是 409）。

- done 且有摘要：狀態轉 summarizing（原子；重複點擊第二次回 409），背景合併重新生成，回 202。
- failed 且沒有摘要列：等同 retry（走一般管線）。
- failed 但有摘要列、處理中、其他狀態：409 INVALID_STATE。
"""
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body

from ..db import regenerate as store
from ..deps import require_meeting
from ..errors import AppError
from ..schemas import MeetingCreated
from ..services import pipeline, regenerate

router = APIRouter(prefix="/api")


@router.post("/meetings/{meeting_id}/regenerate", status_code=202, response_model=MeetingCreated)
def regenerate_meeting(meeting_id: str, background_tasks: BackgroundTasks, body: Any = Body(default=None)):
    """body：`{"rewrite_summary": false}`（選填）。true 時連人工改過的概要與重點也一併重寫；
    待辦與決議的人工內容（鎖定項、手動新增、已完成）無論如何都會保留。"""
    meeting = require_meeting(meeting_id)
    try:
        mode = regenerate.classify(meeting["status"], store.has_summary(meeting_id))
        rewrite_summary = regenerate.parse_request(body)
        if mode == "retry":
            blocked = regenerate.retry_blocker(meeting)
            if blocked:
                raise regenerate.RegenerateRefused("INVALID_STATE", 409, blocked)
    except regenerate.RegenerateRefused as e:
        raise AppError(e.code, e.status, e.message) from None
    try:
        if mode == "retry":
            store.begin_retry(meeting_id)
        else:
            store.begin_regeneration(meeting_id)
    except store.NotRegenerable:
        # 檢查之後、轉狀態之前，別的請求先轉了（例：連點兩次）或會議被刪除
        raise AppError("INVALID_STATE", 409, "會議狀態已改變，無法重新產生（可能已有另一次重新產生在進行）") from None
    if mode == "retry":
        background_tasks.add_task(pipeline.run_meeting, meeting_id)
        return {"id": meeting_id, "status": "queued"}
    background_tasks.add_task(regenerate.run_regeneration, meeting_id, rewrite_summary)
    return {"id": meeting_id, "status": "summarizing"}
