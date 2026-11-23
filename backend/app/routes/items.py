"""待辦事項的 PATCH。

v0.3 只能改 `is_done`；M04 擴充為可改 task、owner、due、due_date、is_done，並可確認新項目（is_new）。
這是**既有端點的擴充**（規格書 §5.6），向下相容：`{"is_done": true}` 的行為與回應不變。
新增與刪除待辦、決議的端點在 routes/items_edit.py。
"""
from typing import Any

from fastapi import APIRouter, Body

from ..schemas import ActionItemOut
from . import _edit

router = APIRouter(prefix="/api")


@router.patch("/meetings/{meeting_id}/action-items/{item_id}", response_model=ActionItemOut)
def patch_action_item(meeting_id: str, item_id: int, body: dict[str, Any] = Body(...)):
    """body：`task`、`owner`、`due`、`due_date`、`is_done`、`is_new`（只能是 false＝確認）任選，至少一個。

    **改內容欄位（task、owner、due、due_date）→ `edited_by_user = 1`（鎖定，K4）；只改 `is_done` 或只確認
    `is_new` → 不鎖定；任何實際變更都會清除 `is_new`。** 值沒有變的欄位不算修改。
    """
    return _edit.patch_item("action", meeting_id, item_id, body)
