"""M04 人工編輯：摘要、待辦、決議的寫入（規格書 v1.1 §5.6）。

每個函式都在**單一交易**內完成，並且一開始就 `BEGIN IMMEDIATE` 取得寫入鎖、再「重新讀取會議狀態」：
路由層的 require_meeting() 檢查與這裡的寫入之間有空窗（例：M05 剛好把狀態切到 summarizing），
只在路由層檢查會讓編輯寫進正在被重新生成的資料裡（K7：結果內容只在 done 時允許編輯）。
鎖定欄位（edited_by_user、origin）也只在這裡寫入；判斷「哪些欄位要寫」的規則是純函式
（services/edit_rules.plan_update），以 planner 參數傳入，讓資料層不依賴 services。

來源欄位（source_idx、source_sec）的內部表示（來源未確認＝-1）只在 db 層處理（K5）。
"""
import json
import sqlite3
from dataclasses import dataclass
from typing import Any, Callable

from .core import connect, now_iso
from .summary import (ACTION_COLS, DECISION_COLS, _load_list, _resolve_text_sources, action_row,
                      decision_row, text_items)


class NotEditable(Exception):
    """會議不存在（status 為 None），或不在 done 狀態（K7）。"""

    def __init__(self, status: str | None):
        super().__init__(status or "missing")
        self.status = status


class NotFound(Exception):
    """找不到要改的項目（或它屬於另一場會議）。label 是給人看的名稱（待辦、決議、摘要）。"""

    def __init__(self, label: str):
        super().__init__(label)
        self.label = label


class BadSource(Exception):
    """重點的 source_idx 指向不存在的逐字稿句子（K5）。"""

    def __init__(self, idx: int):
        super().__init__(str(idx))
        self.idx = idx


def _begin(c: sqlite3.Connection, meeting_id: str) -> None:
    """取得寫入鎖並確認會議仍是 done。失敗時由 connect() 的 with 區塊 rollback。"""
    c.execute("BEGIN IMMEDIATE")
    row = c.execute("SELECT status FROM meetings WHERE id=?", (meeting_id,)).fetchone()
    if row is None:
        raise NotEditable(None)
    if row["status"] != "done":
        raise NotEditable(row["status"])


def _touch(c: sqlite3.Connection, meeting_id: str) -> None:
    c.execute("UPDATE meetings SET updated_at=? WHERE id=?", (now_iso(), meeting_id))


# ---------- 摘要 ----------

def _identity(points: list[dict[str, Any]]) -> list[tuple[str, int | None]]:
    """比較重點是否有變：只看文字與來源編號（source_sec 是由 source_idx 推得的，不算使用者的修改）。"""
    return [(p["text"], p["source_idx"]) for p in points]


def update_summary(meeting_id: str, overview: str | None, key_points: list[dict[str, Any]] | None) -> dict[str, Any]:
    """改概要與／或重點（整份取代）。回傳與 get_result()["summary"] 相同形狀。

    只有「文字或來源編號真的不同」才寫入並設 edited_by_user = 1；沒有差異就什麼都不做。
    source_sec 一律由伺服器依該句 start_sec 回填（K5）；source_idx 不存在 → BadSource。
    """
    with connect() as c:
        _begin(c, meeting_id)
        row = c.execute("SELECT overview, key_points, open_questions, edited_by_user FROM summaries"
                        " WHERE meeting_id=?", (meeting_id,)).fetchone()
        if row is None:
            raise NotFound("摘要")
        current = text_items(_load_list(row["key_points"]))
        new_overview = row["overview"] if overview is None else overview
        new_points = current
        if key_points is not None:
            wanted = {p["source_idx"] for p in key_points if p["source_idx"] is not None}
            if wanted:
                have = {r[0] for r in c.execute(
                    "SELECT idx FROM transcript_segments WHERE meeting_id=?", (meeting_id,))}
                missing = sorted(wanted - have)
                if missing:
                    raise BadSource(missing[0])
            new_points = _resolve_text_sources(
                c, meeting_id, [{"text": p["text"], "source_idx": p["source_idx"], "source_sec": None}
                                for p in key_points])
        changed = new_overview != row["overview"] or _identity(new_points) != _identity(current)
        edited = bool(row["edited_by_user"])
        if changed:
            c.execute("UPDATE summaries SET overview=?, key_points=?, edited_by_user=1 WHERE meeting_id=?",
                      (new_overview, json.dumps(new_points, ensure_ascii=False), meeting_id))
            _touch(c, meeting_id)
            edited = True
        return {"overview": new_overview, "key_points": new_points,
                "open_questions": text_items(_load_list(row["open_questions"])), "edited_by_user": edited}


# ---------- 待辦與決議 ----------

@dataclass(frozen=True)
class _Kind:
    label: str
    cols: str
    select_one: str
    update: str          # 含 {sets} 的樣板；欄位名稱只來自下方 writable（程式內建常數），使用者輸入只進參數
    delete: str
    writable: tuple[str, ...]
    to_dict: Callable[[sqlite3.Row], dict[str, Any]]


_ACTION = _Kind(
    label="待辦",
    cols=ACTION_COLS,
    select_one=f"SELECT {ACTION_COLS} FROM action_items WHERE id=? AND meeting_id=?",
    update="UPDATE action_items SET {sets} WHERE id=? AND meeting_id=?",
    delete="DELETE FROM action_items WHERE id=? AND meeting_id=?",
    writable=("owner", "task", "due", "due_date", "is_done", "is_new", "edited_by_user"),
    to_dict=action_row,
)
_DECISION = _Kind(
    label="決議",
    cols=DECISION_COLS,
    select_one=f"SELECT {DECISION_COLS} FROM decisions WHERE id=? AND meeting_id=?",
    update="UPDATE decisions SET {sets} WHERE id=? AND meeting_id=?",
    delete="DELETE FROM decisions WHERE id=? AND meeting_id=?",
    writable=("content", "is_new", "edited_by_user"),
    to_dict=decision_row,
)
KINDS = {"action": _ACTION, "decision": _DECISION}


def add_action(meeting_id: str, *, task: str, owner: str, due: str | None, due_date: str | None) -> dict[str, Any]:
    """手動新增待辦：origin = 'manual'（鎖定，K4）、沒有來源（source_idx NULL、來源未確認，K5）、不是新項目。"""
    with connect() as c:
        _begin(c, meeting_id)
        cur = c.execute(
            "INSERT INTO action_items (meeting_id, owner, task, due, due_date, is_done, source_sec, source_idx,"
            " edited_by_user, is_new, origin) VALUES (?,?,?,?,?,0,-1,NULL,0,0,'manual')",
            (meeting_id, owner, task, due, due_date))
        _touch(c, meeting_id)
        return _ACTION.to_dict(c.execute(_ACTION.select_one, (cur.lastrowid, meeting_id)).fetchone())


def add_decision(meeting_id: str, *, content: str) -> dict[str, Any]:
    with connect() as c:
        _begin(c, meeting_id)
        cur = c.execute(
            "INSERT INTO decisions (meeting_id, content, source_sec, source_idx, edited_by_user, is_new, origin)"
            " VALUES (?,?,-1,NULL,0,0,'manual')", (meeting_id, content))
        _touch(c, meeting_id)
        return _DECISION.to_dict(c.execute(_DECISION.select_one, (cur.lastrowid, meeting_id)).fetchone())


def update_item(kind: str, meeting_id: str, item_id: int,
                planner: Callable[[dict[str, Any]], dict[str, Any] | None]) -> dict[str, Any]:
    """讀出目前的項目 → planner(目前值) 決定要寫的欄位 → 寫入。planner 回傳 None＝沒有實際差異，不寫入。

    讀、判斷、寫在同一個交易內：兩個同時到達的 PATCH 不會各自拿舊值判斷。
    """
    k = KINDS[kind]
    with connect() as c:
        _begin(c, meeting_id)
        row = c.execute(k.select_one, (item_id, meeting_id)).fetchone()
        if row is None:
            raise NotFound(k.label)
        current = k.to_dict(row)
        sets = planner(current)
        if not sets:
            return current
        unknown = set(sets) - set(k.writable)
        if unknown:                       # 程式錯誤，不是使用者錯誤：寧可失敗也不寫入未列管的欄位
            raise ValueError(f"不可寫入的欄位：{sorted(unknown)}")
        names = [n for n in k.writable if n in sets]
        c.execute(k.update.format(sets=", ".join(f"{n}=?" for n in names)),
                  [int(sets[n]) if isinstance(sets[n], bool) else sets[n] for n in names] + [item_id, meeting_id])
        _touch(c, meeting_id)
        return k.to_dict(c.execute(k.select_one, (item_id, meeting_id)).fetchone())


def delete_item(kind: str, meeting_id: str, item_id: int) -> None:
    """刪除（含鎖定項，§5.6）。"""
    k = KINDS[kind]
    with connect() as c:
        _begin(c, meeting_id)
        if c.execute(k.delete, (item_id, meeting_id)).rowcount == 0:
            raise NotFound(k.label)
        _touch(c, meeting_id)
