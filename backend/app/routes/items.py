"""待辦事項。"""
from fastapi import APIRouter

from .. import db
from ..errors import AppError
from ..schemas import ActionItemOut, ActionItemPatch
from ..deps import require_meeting

router = APIRouter(prefix="/api")


@router.patch("/meetings/{meeting_id}/action-items/{item_id}", response_model=ActionItemOut)
def patch_action_item(meeting_id: str, item_id: int, body: ActionItemPatch):
    meeting = require_meeting(meeting_id)
    if meeting["status"] != "done":
        raise AppError("INVALID_STATE", 409, "會議尚未完成")
    item = db.set_action_done(meeting_id, item_id, body.is_done)
    if item is None:
        raise AppError("NOT_FOUND", 404, "找不到這個待辦")
    return item
