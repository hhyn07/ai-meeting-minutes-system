"""多個路由模組共用的小工具（底線開頭：不會被 main.py 當成路由模組自動掛載）。"""
import re
from datetime import date

from .. import config, db
from ..errors import AppError

# ---------- 取得會議 ----------


def _require(meeting_id: str) -> dict:
    meeting = db.get_meeting(meeting_id)
    if meeting is None:
        raise AppError("NOT_FOUND", 404, "找不到這場會議")
    return meeting


def _require_idle(meeting: dict, action: str) -> None:
    if meeting["status"] in db.PROCESSING:
        raise AppError("INVALID_STATE", 409, f"會議處理中，無法{action}")


# ---------- 欄位驗證（建立與修改共用） ----------

def _check_title(title: str) -> str:
    title = (title or "").strip()
    if not title:
        raise AppError("VALIDATION_ERROR", 422, "標題不可空白")
    if len(title) > config.MAX_TITLE_LEN:
        raise AppError("VALIDATION_ERROR", 422, f"標題不可超過 {config.MAX_TITLE_LEN} 字")
    return title


def _check_date(value: str | None) -> str:
    if value is None or not value.strip():
        return date.today().isoformat()
    value = value.strip()
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError
        date.fromisoformat(value)
    except ValueError:
        raise AppError("VALIDATION_ERROR", 422, "日期格式錯誤，請使用 YYYY-MM-DD") from None
    return value


def _check_participants(value: str | list[str] | None) -> list[str]:
    if isinstance(value, list):
        names = [p.strip() for p in value if isinstance(p, str) and p.strip()]
    else:
        names = [p.strip() for p in re.split(r"[,，]", value or "") if p.strip()]
    if len(names) > config.MAX_PARTICIPANTS:
        raise AppError("VALIDATION_ERROR", 422, f"參與者最多 {config.MAX_PARTICIPANTS} 人")
    return names
