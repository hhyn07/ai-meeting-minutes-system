"""M04 人工編輯的路由共用邏輯（底線開頭：不會被 main.py 當成路由模組自動掛載）。

順序固定：404（會議不存在或不在範圍，K3）→ 409（處理中或非 done，K7）→ 422（欄位驗證）→ 404（項目不存在）。
驗證放在狀態檢查之後（見 services/edit_rules.py 開頭的說明），所以路由的 body 參數是原始 dict，
不是 pydantic 模型。實際寫入與「done 才能寫」的重新驗證在 db/editing.py 的單一交易內。
"""
from contextlib import contextmanager
from typing import Any, Iterator

from ..db import editing
from ..deps import require_meeting
from ..errors import AppError
from ..services import edit_rules

_LABEL = {"action": "待辦", "decision": "決議"}


def meeting_for_edit(meeting_id: str) -> dict[str, Any]:
    """取得可編輯的會議（K3 require_meeting；處理中 409；非 done 409）。"""
    meeting = require_meeting(meeting_id, idle=True, action="編輯")
    if meeting["status"] != "done":
        raise AppError("INVALID_STATE", 409, "會議尚未完成")
    return meeting


@contextmanager
def translated() -> Iterator[None]:
    """把規則層與資料層的例外轉成統一錯誤格式（K10；沿用既有代碼，不新增）。"""
    try:
        yield
    except edit_rules.EditError as e:
        raise AppError(e.code, e.status, e.message) from None
    except editing.NotEditable as e:
        # 檢查之後、寫入之前狀態變了（或會議剛被刪除）：與路由層的檢查給同樣的答案
        if e.status is None:
            raise AppError("NOT_FOUND", 404, "找不到這場會議") from None
        if e.status in ("queued", "transcribing", "summarizing"):
            raise AppError("INVALID_STATE", 409, "會議處理中，無法編輯") from None
        raise AppError("INVALID_STATE", 409, "會議尚未完成") from None
    except editing.NotFound as e:
        raise AppError("NOT_FOUND", 404, f"找不到這個{e.label}" if e.label != "摘要" else "找不到摘要") from None
    except editing.BadSource as e:
        raise AppError("VALIDATION_ERROR", 422, f"欄位 key_points 不合法：來源句編號 {e.idx} 不存在") from None


def patch_summary(meeting_id: str, body: Any) -> dict[str, Any]:
    meeting_for_edit(meeting_id)
    with translated():
        changes = edit_rules.parse_summary_patch(body)
        return editing.update_summary(meeting_id, changes.get("overview"), changes.get("key_points"))


def create_item(kind: str, meeting_id: str, body: Any) -> dict[str, Any]:
    meeting_for_edit(meeting_id)
    with translated():
        fields = edit_rules.parse_item_create(kind, body)
        return editing.add_action(meeting_id, **fields) if kind == "action" else editing.add_decision(meeting_id, **fields)


def patch_item(kind: str, meeting_id: str, item_id: int, body: Any) -> dict[str, Any]:
    meeting_for_edit(meeting_id)
    with translated():
        changes = edit_rules.parse_item_patch(kind, body)
        return editing.update_item(kind, meeting_id, item_id,
                                   lambda current: edit_rules.plan_update(kind, current, changes))


def delete_item(kind: str, meeting_id: str, item_id: int) -> None:
    meeting_for_edit(meeting_id)
    with translated():
        editing.delete_item(kind, meeting_id, item_id)
