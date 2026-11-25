"""M05 重新生成的資料層（規格書 v1.1 §5.7、契約 K4／K5／K7）。

每個寫入函式都在**單一交易**內完成，並且一開始就 `BEGIN IMMEDIATE` 取得寫入鎖、再「重新讀取會議狀態」
（與 db/editing.py 相同的做法）：路由層或背景任務看到的狀態與實際寫入之間有空窗，只在外面檢查會有競態——
例：兩次同時按下「重新產生」、重新產生進行中會議被刪除、M04 的編輯剛好在狀態切換之間到達。

| 函式 | 作用 |
|---|---|
| begin_regeneration | done 且有摘要 → summarizing（原子；第二次呼叫看到 summarizing，丟 NotRegenerable → 409） |
| begin_retry | failed 且沒有摘要 → queued（等同重試；原子，避免重複點擊啟動兩個背景任務） |
| apply_regeneration | 合併待辦與決議、處理摘要、更新 generated_at、狀態回 done——全部同一個交易 |
| fail_regeneration | 失敗：資料完全不動、狀態回 done、error_message 寫入原因（K7） |

合併的**規則**是純函式（services/merge.plan_merge），以 planner 參數傳入，讓資料層不依賴 services。
來源欄位（source_idx、source_sec）的內部表示（來源未確認＝-1）只在 db 層處理（K5）。
本檔不記錄任何逐字稿或摘要內容；回傳的統計只有數量（H-7）。
"""
import json
import sqlite3
from typing import Any, Callable, Sequence

from .core import connect, now_iso
from .summary import (ACTION_COLS, DECISION_COLS, _resolve_text_sources, action_row, decision_row,
                      text_items)

INTERRUPTED_MESSAGE = "重新產生被中斷，原內容未變動"      # repair_interrupted 也使用（db/meetings.py）

# planner(kind, old_items, new_items) -> MergePlan；kind 為 "action" 或 "decision"
Planner = Callable[[str, list[dict[str, Any]], list[dict[str, Any]]], Any]


class NotRegenerable(Exception):
    """會議不存在（status 為 None），或目前狀態不允許這個操作。"""

    def __init__(self, status: str | None, has_summary: bool = False):
        super().__init__(status or "missing")
        self.status = status
        self.has_summary = has_summary


def has_summary(meeting_id: str) -> bool:
    """是否已有摘要列。「重新生成」的定義是：狀態 summarizing 且已存在摘要列（K7）。"""
    with connect() as c:
        return c.execute("SELECT 1 FROM summaries WHERE meeting_id=?", (meeting_id,)).fetchone() is not None


def get_generated_at(meeting_id: str) -> str | None:
    with connect() as c:
        row = c.execute("SELECT generated_at FROM summaries WHERE meeting_id=?", (meeting_id,)).fetchone()
    return row["generated_at"] if row else None


def _state(c: sqlite3.Connection, meeting_id: str) -> tuple[str | None, bool]:
    row = c.execute("SELECT status FROM meetings WHERE id=?", (meeting_id,)).fetchone()
    if row is None:
        return None, False
    has = c.execute("SELECT 1 FROM summaries WHERE meeting_id=?", (meeting_id,)).fetchone() is not None
    return row["status"], has


# ---------- 開始 ----------

def begin_regeneration(meeting_id: str) -> None:
    """done 且有摘要 → summarizing。既有結果與 error_message 都不動（成功時才清除 error_message，§5.7 步驟 5）。"""
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        status, has = _state(c, meeting_id)
        if status != "done" or not has:
            raise NotRegenerable(status, has)
        c.execute("UPDATE meetings SET status='summarizing', updated_at=? WHERE id=?", (now_iso(), meeting_id))


def begin_retry(meeting_id: str) -> None:
    """failed 且沒有摘要 → queued（等同 /retry，之後走一般管線）。"""
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        status, has = _state(c, meeting_id)
        if status != "failed" or has:
            raise NotRegenerable(status, has)
        c.execute("UPDATE meetings SET status='queued', failed_stage=NULL, error_message=NULL, updated_at=?"
                  " WHERE id=?", (now_iso(), meeting_id))


# ---------- 合併 ----------

def _sec(item: dict[str, Any]) -> float:
    return -1.0 if item.get("source_sec") is None else float(item["source_sec"])


def _checked(c: sqlite3.Connection, meeting_id: str, items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """K5：source_idx 必須是存在的句子，source_sec 一律由伺服器依該句 start_sec 回填，不採信呼叫端給的秒數。"""
    return _resolve_text_sources(
        c, meeting_id, [{**it, "source_idx": it.get("source_idx"), "source_sec": None} for it in items])


def _merge_actions(c, meeting_id: str, new: list[dict[str, Any]], planner: Planner) -> dict[str, int]:
    old = [action_row(r) for r in c.execute(
        f"SELECT {ACTION_COLS} FROM action_items WHERE meeting_id=? ORDER BY id", (meeting_id,))]
    plan = planner("action", old, new)
    for old_id, ni in plan.update:
        n = new[ni]
        # 沿用舊項目的 id、is_done、is_new；內容與來源以新結果更新。due_date 以新結果為準（沒有＝NULL）：
        # 未鎖定的舊 AI 項目的 due_date 只可能來自 AI（人工改它會鎖定），因此不會蓋掉人工資料。
        c.execute("UPDATE action_items SET owner=?, task=?, due=?, due_date=?, source_sec=?, source_idx=?"
                  " WHERE id=? AND meeting_id=?",
                  (n["owner"], n["task"], n.get("due"), n.get("due_date"), _sec(n), n.get("source_idx"),
                   old_id, meeting_id))
    for ni in plan.insert:
        n = new[ni]
        c.execute("INSERT INTO action_items (meeting_id, owner, task, due, due_date, is_done, source_sec, source_idx,"
                  " edited_by_user, is_new, origin) VALUES (?,?,?,?,?,0,?,?,0,1,'ai')",
                  (meeting_id, n["owner"], n["task"], n.get("due"), n.get("due_date"), _sec(n), n.get("source_idx")))
    c.executemany("DELETE FROM action_items WHERE id=? AND meeting_id=?", [(i, meeting_id) for i in plan.delete])
    return _counts(plan)


def _merge_decisions(c, meeting_id: str, new: list[dict[str, Any]], planner: Planner) -> dict[str, int]:
    old = [decision_row(r) for r in c.execute(
        f"SELECT {DECISION_COLS} FROM decisions WHERE meeting_id=? ORDER BY id", (meeting_id,))]
    plan = planner("decision", old, new)
    for old_id, ni in plan.update:
        n = new[ni]
        c.execute("UPDATE decisions SET content=?, source_sec=?, source_idx=? WHERE id=? AND meeting_id=?",
                  (n["content"], _sec(n), n.get("source_idx"), old_id, meeting_id))
    for ni in plan.insert:
        n = new[ni]
        c.execute("INSERT INTO decisions (meeting_id, content, source_sec, source_idx, edited_by_user, is_new, origin)"
                  " VALUES (?,?,?,?,0,1,'ai')", (meeting_id, n["content"], _sec(n), n.get("source_idx")))
    c.executemany("DELETE FROM decisions WHERE id=? AND meeting_id=?", [(i, meeting_id) for i in plan.delete])
    return _counts(plan)


def _counts(plan: Any) -> dict[str, int]:
    return {"kept": len(plan.keep), "updated": len(plan.update), "added": len(plan.insert),
            "duplicates": len(plan.duplicates), "deleted": len(plan.delete)}


def apply_regeneration(
    meeting_id: str, *, overview: str, key_points: list[Any], open_questions: list[Any],
    action_items: list[dict[str, Any]], decisions: list[dict[str, Any]],
    rewrite_summary: bool, planner: Planner,
) -> dict[str, Any]:
    """合併這次的結果（§5.7 步驟 3 到 5），全部在同一個交易內；任何例外都會整個回滾，資料完全不變。

    - 待辦與決議：依 planner（services/merge.plan_merge）合併。新增的項目 is_new = 1。
    - 摘要：edited_by_user = 0 → 概要與重點整批取代；= 1 → 預設保留人工版本，rewrite_summary 才覆蓋
      （覆蓋後概要與重點不再有人工內容，edited_by_user 回到 0）。
      待確認事項沒有人工編輯入口（M04 的 PATCH /summary 只改概要與重點），一律以新結果取代。
    - 成功：generated_at 更新、error_message 清除、狀態回 done。

    必須處於 summarizing 且有摘要列，否則丟 NotRegenerable（例：處理期間會議被刪除）。
    回傳只含數量的統計，供日誌與測試使用。
    """
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        status, has = _state(c, meeting_id)
        if status != "summarizing" or not has:
            raise NotRegenerable(status, has)
        s = c.execute("SELECT edited_by_user FROM summaries WHERE meeting_id=?", (meeting_id,)).fetchone()

        actions = _merge_actions(c, meeting_id, _checked(c, meeting_id, action_items), planner)
        decs = _merge_decisions(c, meeting_id, _checked(c, meeting_id, decisions), planner)

        now = now_iso()
        questions = _checked(c, meeting_id, text_items(open_questions))
        keep_human = bool(s["edited_by_user"]) and not rewrite_summary
        if keep_human:
            c.execute("UPDATE summaries SET open_questions=?, generated_at=? WHERE meeting_id=?",
                      (json.dumps(questions, ensure_ascii=False), now, meeting_id))
        else:
            points = _checked(c, meeting_id, text_items(key_points))
            c.execute("UPDATE summaries SET overview=?, key_points=?, open_questions=?, edited_by_user=0,"
                      " generated_at=? WHERE meeting_id=?",
                      (overview, json.dumps(points, ensure_ascii=False),
                       json.dumps(questions, ensure_ascii=False), now, meeting_id))
        c.execute("UPDATE meetings SET status='done', failed_stage=NULL, error_message=NULL, updated_at=?"
                  " WHERE id=?", (now, meeting_id))
        return {"actions": actions, "decisions": decs, "summary_replaced": not keep_human}


# ---------- 失敗 ----------

def fail_regeneration(meeting_id: str, message: str) -> bool:
    """重新生成失敗（K7）：資料完全不動、狀態回 done、error_message 寫入原因。

    回傳 False＝不是「summarizing 且有摘要列」（會議已被刪除、或狀態已被別處改變），什麼都沒寫；
    呼叫端不應再用 fail_meeting 蓋掉別人的狀態。
    """
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        status, has = _state(c, meeting_id)
        if status != "summarizing" or not has:
            return False
        c.execute("UPDATE meetings SET status='done', failed_stage=NULL, error_message=?, updated_at=?"
                  " WHERE id=?", (message[:500], now_iso(), meeting_id))
        return True
