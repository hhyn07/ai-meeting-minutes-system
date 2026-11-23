"""M04：待辦的新增與刪除、決議的新增／修改／刪除。實作在 routes/_edit.py。

待辦的 PATCH 仍在 routes/items.py（既有端點，M04 擴充它）：同一個「方法＋路徑」不能由兩個路由模組各註冊一次
（先掛載的會吞掉另一個），所以不在這裡重複定義。
"""
from typing import Any

from fastapi import APIRouter, Body, Response

from ..schemas import ActionItemOut, DecisionOut
from . import _edit

router = APIRouter(prefix="/api")


@router.post("/meetings/{meeting_id}/action-items", status_code=201, response_model=ActionItemOut)
def create_action_item(meeting_id: str, body: dict[str, Any] = Body(...)):
    """body：`{task: 1–500 字, owner?: ≤50 字（空白＝未指定）, due?: ≤50 字, due_date?: YYYY-MM-DD｜null}`。
    新項目 `origin = 'manual'`（鎖定）、沒有來源。"""
    return _edit.create_item("action", meeting_id, body)


@router.delete("/meetings/{meeting_id}/action-items/{item_id}", status_code=204, response_class=Response)
def delete_action_item(meeting_id: str, item_id: int):
    """刪除待辦（含鎖定項）。成功回 204。"""
    _edit.delete_item("action", meeting_id, item_id)
    return Response(status_code=204)


@router.post("/meetings/{meeting_id}/decisions", status_code=201, response_model=DecisionOut)
def create_decision(meeting_id: str, body: dict[str, Any] = Body(...)):
    """body：`{content: 1–500 字}`。新項目 `origin = 'manual'`（鎖定）、沒有來源。"""
    return _edit.create_item("decision", meeting_id, body)


@router.patch("/meetings/{meeting_id}/decisions/{item_id}", response_model=DecisionOut)
def patch_decision(meeting_id: str, item_id: int, body: dict[str, Any] = Body(...)):
    """body：`{content?, is_new?: false}`。改內容 → 鎖定；只確認 `is_new` → 不鎖定；任何變更都清 `is_new`。"""
    return _edit.patch_item("decision", meeting_id, item_id, body)


@router.delete("/meetings/{meeting_id}/decisions/{item_id}", status_code=204, response_class=Response)
def delete_decision(meeting_id: str, item_id: int):
    """刪除決議（含鎖定項）。成功回 204。"""
    _edit.delete_item("decision", meeting_id, item_id)
    return Response(status_code=204)
