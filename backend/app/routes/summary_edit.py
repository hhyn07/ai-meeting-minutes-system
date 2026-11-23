"""M04：PATCH /api/meetings/{id}/summary（概要、重點）。實作在 routes/_edit.py。"""
from typing import Any

from fastapi import APIRouter, Body

from ..schemas import SummaryOut
from . import _edit

router = APIRouter(prefix="/api")


@router.patch("/meetings/{meeting_id}/summary", response_model=SummaryOut)
def patch_summary(meeting_id: str, body: dict[str, Any] = Body(...)):
    """body：`{overview?: 1–2000 字, key_points?: [{text, source_idx?}]（整份取代，1–7 項）}`，至少一個。

    只有內容真的不同才會寫入並把 `summaries.edited_by_user` 設為 1（鎖定，重新生成時預設保留）。
    只在會議為 `done` 時可用：處理中或其他狀態 409、找不到 404、欄位錯誤 422。
    """
    return _edit.patch_summary(meeting_id, body)
