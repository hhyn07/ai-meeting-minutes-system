"""取得會議與資料範圍（契約 K3）。

所有端點取得會議「只能」透過 require_meeting()；所有跨會議查詢（列表、搜尋、待辦看板）
必須帶 scope()。這樣 M17（登入）只要改這個檔案，就能讓所有模組自動套用擁有者限制，
不用回頭改任何路由。契約測試 tests/test_contract_access.py 會擋下直接呼叫 db.get_meeting(。
"""
from dataclasses import dataclass

from . import db
from .errors import AppError


@dataclass(frozen=True)
class Scope:
    """資料範圍。owner_id 為 None＝不限（目前永遠如此；M17 啟用登入後填入目前使用者）。"""
    owner_id: int | None = None

    @property
    def unrestricted(self) -> bool:
        return self.owner_id is None


def scope() -> Scope:
    """目前請求的資料範圍。M17 之前一律不限。"""
    return Scope()


def require_meeting(meeting_id: str, idle: bool = False, action: str = "操作") -> dict:
    """取得會議；找不到或不在目前範圍內一律 404（不透露會議是否存在）。

    idle=True 時，處理中（queued、transcribing、summarizing）回 409 INVALID_STATE，
    訊息為「會議處理中，無法{action}」。
    """
    meeting = db.get_meeting(meeting_id)
    current = scope()
    if meeting is None or (not current.unrestricted and meeting.get("owner_id") != current.owner_id):
        raise AppError("NOT_FOUND", 404, "找不到這場會議")
    if idle and meeting["status"] in db.PROCESSING:
        raise AppError("INVALID_STATE", 409, f"會議處理中，無法{action}")
    return meeting
