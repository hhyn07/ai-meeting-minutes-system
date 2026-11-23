"""M04 人工編輯：欄位驗證、文字清理與鎖定規則（規格書 v1.1 §5.6、契約 K4／K5／K6）。

**純函式，只用標準函式庫**：沒有 FastAPI、pydantic、資料庫，所以可以單獨測試（tests/test_edit_rules.py）。
請求內容一律以 dict 傳進來，由這裡驗證並回傳「清理後」的結果；驗證失敗丟 EditError（路由層轉成
{"error": {"code", "message"}}，K10 沿用既有代碼 VALIDATION_ERROR／422）。

為什麼不用 pydantic 模型：FastAPI 會在進入路由函式「之前」驗證 body，使得「處理中」的會議收到格式錯誤的
請求時回 422 而不是 409。規格要求的順序是 404 → 409 → 422，所以驗證放在狀態檢查之後。

錯誤訊息只含欄位名稱與原因，不回顯使用者輸入的內容（日誌與回應都不帶逐字稿或摘要內容，H-7）。
"""
import re
from datetime import date
from typing import Any, Callable

UNASSIGNED = "未指定"          # 與 schemas.UNASSIGNED 相同（測試會比對，避免兩邊漂移）

# ---------- 長度限制（規格書 §5.6「驗證」）；以 Unicode 碼位計算，與前端 rules.ts 一致 ----------
OVERVIEW_MAX = 2000
TASK_MAX = 500
CONTENT_MAX = 500
OWNER_MAX = 50
DUE_MAX = 50
KEY_POINTS_MIN = 1
KEY_POINTS_MAX = 7
KEY_POINT_TEXT_MAX = 500      # 規格沒有明訂；與待辦、決議一致（見 docs/modules/M04 決定 D6）

KINDS = ("action", "decision")

# 內容欄位：這些欄位「實際有變動」才算人工修改而鎖定（K4）。is_done、is_new 不算內容。
CONTENT_FIELDS: dict[str, tuple[str, ...]] = {
    "action": ("owner", "task", "due", "due_date"),
    "decision": ("content",),
}
_ALLOWED_CREATE = {"action": {"task", "owner", "due", "due_date"}, "decision": {"content"}}
_ALLOWED_PATCH = {"action": {"task", "owner", "due", "due_date", "is_done", "is_new"},
                  "decision": {"content", "is_new"}}


class EditError(Exception):
    """驗證失敗。code／status／message 對應統一錯誤格式。"""

    def __init__(self, code: str, status: int, message: str):
        super().__init__(message)
        self.code = code
        self.status = status
        self.message = message


def invalid(field: str, reason: str) -> EditError:
    return EditError("VALIDATION_ERROR", 422, f"欄位 {field} 不合法：{reason}")


# ---------- 文字清理 ----------

# C0／C1 控制字元（保留 \t \n \r，由下面各函式另行處理）。NUL 之類的字元會讓某些工具把字串截斷。
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_NEWLINES = re.compile(r"\r\n|[\r\u2028\u2029]")


def single_line(value: str) -> str:
    """單行文字：控制字元移除、內部換行與 Tab 改成一個空白、頭尾空白去除。

    待辦、決議、重點會被放進 Markdown 表格與清單；內部換行會讓匯出的版面錯亂
    （例：夾帶「## 標題」），所以與 LLM 輸出的 LLMTextItem 一樣壓成單行。"""
    s = _CONTROL.sub("", value)
    s = re.sub(r"\s*(?:\r\n|[\r\n\u2028\u2029])+\s*", " ", s)
    return s.replace("\t", " ").strip()


def multi_line(value: str) -> str:
    """多行文字（概要）：控制字元移除、換行統一為 \\n、頭尾空白去除；保留段落。"""
    s = _CONTROL.sub("", value)
    return _NEWLINES.sub("\n", s).strip()


def _text(field: str, value: Any, max_len: int, *, multiline: bool = False) -> str:
    """必填文字：必須是字串，清理後長度 1 到 max_len。"""
    if not isinstance(value, str):
        raise invalid(field, "必須是文字")
    s = multi_line(value) if multiline else single_line(value)
    if not s:
        raise invalid(field, "不可空白")
    if len(s) > max_len:
        raise invalid(field, f"不可超過 {max_len} 字")
    return s


def overview(value: Any) -> str:
    return _text("overview", value, OVERVIEW_MAX, multiline=True)


def task(value: Any) -> str:
    return _text("task", value, TASK_MAX)


def content(value: Any) -> str:
    return _text("content", value, CONTENT_MAX)


def owner(value: Any) -> str:
    """負責人：沒填、null、空白一律改為「未指定」（§5.6）；最多 50 字。"""
    if value is None:
        return UNASSIGNED
    if not isinstance(value, str):
        raise invalid("owner", "必須是文字或 null")
    s = single_line(value)
    if not s:
        return UNASSIGNED
    if len(s) > OWNER_MAX:
        raise invalid("owner", f"不可超過 {OWNER_MAX} 字")
    return s


def due(value: Any) -> str | None:
    """期限字樣（自由文字，例：「下週五」）：null、空白＝沒有期限；最多 50 字。"""
    if value is None:
        return None
    if not isinstance(value, str):
        raise invalid("due", "必須是文字或 null")
    s = single_line(value)
    if not s:
        return None
    if len(s) > DUE_MAX:
        raise invalid("due", f"不可超過 {DUE_MAX} 字")
    return s


def due_date(value: Any) -> str | None:
    """期限日期（K1）：YYYY-MM-DD 的有效日期，或 null。UI 由 M13b 提供，這裡只負責驗證。"""
    if value is None:
        return None
    if not isinstance(value, str):
        raise invalid("due_date", "必須是 YYYY-MM-DD 或 null")
    s = value.strip()
    # [0-9]（不用 \d）：\d 在 Python 會比對全形數字等 Unicode 數字
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
        raise invalid("due_date", "格式需為 YYYY-MM-DD 或 null")
    try:
        date.fromisoformat(s)
    except ValueError:
        raise invalid("due_date", "不是有效的日期") from None
    return s


def _source_idx(field: str, value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise invalid(field, "必須是 0 以上的整數或 null")
    return value


def key_points(value: Any) -> list[dict[str, Any]]:
    """重點（整份取代，1 到 7 項）。每項 {text, source_idx?}；source_sec 一律忽略，由伺服器依該句
    start_sec 回填（K5：不採信呼叫端給的秒數）。其他欄位視為錯誤。"""
    if not isinstance(value, list):
        raise invalid("key_points", "必須是陣列")
    if not KEY_POINTS_MIN <= len(value) <= KEY_POINTS_MAX:
        raise invalid("key_points", f"需為 {KEY_POINTS_MIN} 到 {KEY_POINTS_MAX} 項")
    out = []
    for i, p in enumerate(value):
        field = f"key_points[{i}]"
        if not isinstance(p, dict):
            raise invalid(field, "必須是 {text, source_idx} 物件")
        extra = set(p) - {"text", "source_idx", "source_sec"}
        if extra:
            raise invalid(field, "含有不支援的欄位")
        out.append({"text": _text(f"{field}.text", p.get("text"), KEY_POINT_TEXT_MAX),
                    "source_idx": _source_idx(f"{field}.source_idx", p.get("source_idx"))})
    return out


# ---------- 請求內容 ----------

def _object(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise EditError("VALIDATION_ERROR", 422, "請求內容必須是 JSON 物件")
    return body


def _reject_unknown(body: dict[str, Any], allowed: set[str]) -> None:
    """未知欄位一律 422（不是默默忽略）：避免 edited_by_user、origin 這類內部欄位被呼叫端直接寫入。
    訊息不回顯欄位名稱（名稱是使用者輸入，H-7），只列出可用的欄位。"""
    for key in body:
        if key not in allowed:
            raise EditError("VALIDATION_ERROR", 422, f"請求含有不支援的欄位（可用：{'、'.join(sorted(allowed))}）")


def parse_summary_patch(body: Any) -> dict[str, Any]:
    """PATCH /summary：{overview?, key_points?}，至少要有一個。"""
    body = _object(body)
    _reject_unknown(body, {"overview", "key_points"})
    out: dict[str, Any] = {}
    if "overview" in body:
        out["overview"] = overview(body["overview"])
    if "key_points" in body:
        out["key_points"] = key_points(body["key_points"])
    if not out:
        raise EditError("VALIDATION_ERROR", 422, "沒有要修改的欄位（可修改 overview、key_points）")
    return out


def parse_item_create(kind: str, body: Any) -> dict[str, Any]:
    """POST 待辦 {task, owner?, due?, due_date?}／決議 {content}。回傳完整、已清理的欄位。"""
    body = _object(body)
    _reject_unknown(body, _ALLOWED_CREATE[kind])
    if kind == "decision":
        return {"content": content(body.get("content"))}
    return {"task": task(body.get("task")), "owner": owner(body.get("owner")),
            "due": due(body.get("due")), "due_date": due_date(body.get("due_date"))}


_CLEANERS: dict[str, Callable[[Any], Any]] = {
    "task": task, "content": content, "owner": owner, "due": due, "due_date": due_date,
}


def parse_item_patch(kind: str, body: Any) -> dict[str, Any]:
    """PATCH 待辦／決議：只回傳「有送的欄位」（已清理）。

    - owner／due／due_date 送 null＝清除（owner 變回「未指定」）；task／content 不可為 null。
    - is_done 必須是布林值（只有待辦有）。
    - is_new 只能是 false（「確認」）：true 由 M05 重新生成時自己設定，不開放給使用者。
    """
    body = _object(body)
    _reject_unknown(body, _ALLOWED_PATCH[kind])
    out: dict[str, Any] = {}
    for key, value in body.items():
        if key == "is_done":
            if not isinstance(value, bool):
                raise invalid("is_done", "必須是 true 或 false")
            out[key] = value
        elif key == "is_new":
            if value is not False:
                raise invalid("is_new", "只能設為 false（確認這個新項目）")
            out[key] = False
        else:
            out[key] = _CLEANERS[key](value)
    if not out:
        fields = "、".join(sorted(_ALLOWED_PATCH[kind]))
        raise EditError("VALIDATION_ERROR", 422, f"沒有要修改的欄位（可修改 {fields}）")
    return out


# ---------- 鎖定語意（K4） ----------

def is_locked(item: dict[str, Any]) -> bool:
    """K4：edited_by_user = 1 或 origin = 'manual' ＝ 鎖定（重新生成時原樣保留）。"""
    return bool(item.get("edited_by_user")) or item.get("origin") == "manual"


def plan_update(kind: str, current: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any] | None:
    """決定 PATCH 要寫入哪些欄位；沒有任何「實際差異」回傳 None（不寫入、不鎖定、不改 is_new）。

    - 內容欄位（K4）的值真的不同 → 寫入並 edited_by_user = True（鎖定）。
    - 只有 is_done 改變、或只有確認 is_new → 不鎖定（K4）。
    - 任何實際變更都清除 is_new（§5.6「任何變更都會清 is_new」）。
    以「值有沒有變」而不是「有沒有送這個欄位」判斷：前端勾選時就算把整列一起送出，也不會誤鎖。
    """
    sets: dict[str, Any] = {}
    for field in CONTENT_FIELDS[kind]:
        if field in changes and changes[field] != current.get(field):
            sets[field] = changes[field]
    content_changed = bool(sets)
    if kind == "action" and "is_done" in changes and changes["is_done"] != bool(current.get("is_done")):
        sets["is_done"] = changes["is_done"]
    confirm = "is_new" in changes and bool(current.get("is_new"))
    if not sets and not confirm:
        return None
    if current.get("is_new"):
        sets["is_new"] = False
    if content_changed:
        sets["edited_by_user"] = True
    return sets
