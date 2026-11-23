"""摘要結果：summaries、action_items、decisions 的整批寫入與讀取。"""
import json
from typing import Any

from .core import _src, connect, now_iso
from .transcript import get_segments


def text_items(raw: Any) -> list[dict[str, Any]]:
    """重點、待確認事項的對外形狀（契約 K6）：[{text, source_idx, source_sec}]。

    - 舊資料（S0-A PR 5b 以前）是字串陣列：轉成 {text, source_idx: None, source_sec: None}。
    - 物件只保留這三個欄位；text 不是字串或空白的項目略過（不讓一筆壞資料弄壞整份回應）。
    - source_sec 為 None＝來源未確認（K5）。JSON 欄位可以存 null，所以不使用 -1。
    """
    out: list[dict[str, Any]] = []
    for x in raw if isinstance(raw, list) else []:
        if isinstance(x, str):
            text, idx, sec = x, None, None
        elif isinstance(x, dict) and isinstance(x.get("text"), str):
            text, idx, sec = x["text"], x.get("source_idx"), x.get("source_sec")
        else:
            continue
        if not text.strip():
            continue
        out.append({"text": text,
                    "source_idx": idx if isinstance(idx, int) and not isinstance(idx, bool) and idx >= 0 else None,
                    "source_sec": float(sec) if isinstance(sec, (int, float)) and not isinstance(sec, bool)
                    and sec >= 0 else None})
    return out


def _load_list(raw: Any) -> list[Any]:
    """讀取 JSON 陣列欄位；欄位損毀（不是合法 JSON 或不是陣列）時視為空，不讓一筆壞資料弄壞整份回應。"""
    try:
        v = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    return v if isinstance(v, list) else []


# 待辦、決議的對外欄位（K1 的 edited_by_user／is_new／origin／due_date 於 M04 起對外提供，
# 前端才能顯示鎖頭、「新」與「手動新增」）。get_result 與 M04 的寫入端（db/editing.py）共用，形狀只有一份。
ACTION_COLS = "id, owner, task, due, due_date, is_done, source_sec, source_idx, edited_by_user, is_new, origin"
DECISION_COLS = "id, content, source_sec, source_idx, edited_by_user, is_new, origin"


def _flags(d: dict[str, Any]) -> dict[str, Any]:
    for k in ("is_done", "edited_by_user", "is_new"):
        if k in d:
            d[k] = bool(d[k])
    return d


def action_row(row) -> dict[str, Any]:
    """待辦一列 → 對外形狀（來源 -1 轉 None；0/1 轉布林）。"""
    return _flags(_src(row))


def decision_row(row) -> dict[str, Any]:
    return _flags(_src(row))


def _resolve_text_sources(c, meeting_id: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """K5：source_idx 必須是存在的句子；source_sec 一律由伺服器依該句 start_sec 回填，不採信呼叫端給的秒數
    （沒有時間戳記的會議為 0.0，與 llm.resolve_sources 相同）。不存在的句編號 → 來源未確認。"""
    if not any(it["source_idx"] is not None for it in items):
        return [{**it, "source_sec": None} for it in items]
    row = c.execute("SELECT has_timestamps FROM meetings WHERE id=?", (meeting_id,)).fetchone()
    has_ts = bool(row[0]) if row else True
    starts = {r[0]: r[1] for r in c.execute(
        "SELECT idx, start_sec FROM transcript_segments WHERE meeting_id=?", (meeting_id,))}
    out = []
    for it in items:
        idx = it["source_idx"]
        if idx is None or idx not in starts:
            out.append({**it, "source_idx": None, "source_sec": None})
        else:
            out.append({**it, "source_sec": float(starts[idx]) if has_ts else 0.0})
    return out


def clear_summary(meeting_id: str) -> None:
    with connect() as c:
        c.execute("DELETE FROM summaries WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM action_items WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM decisions WHERE meeting_id=?", (meeting_id,))


def save_summary(
    meeting_id: str, overview: str, key_points: list[Any],
    action_items: list[dict[str, Any]], decisions: list[dict[str, Any]],
    open_questions: list[Any] | None = None,
) -> None:
    """同一個交易內寫入 summary、action_items、decisions，並把狀態設為 done。

    key_points、open_questions（M02，沒給＝[]）可以是字串或 {text, source_idx, source_sec}，
    一律以物件形狀存放（K6）；source_sec 由伺服器依該句 start_sec 回填（K5）。
    待辦、決議的 source_sec 為 None 代表「來源未確認」，以 -1 存放（欄位為 NOT NULL）。
    generated_at（K1）寫入這次產生的時間，M05 用它判斷摘要是否過時。
    """
    def sec(item: dict[str, Any]) -> float:
        return -1.0 if item.get("source_sec") is None else float(item["source_sec"])

    now = now_iso()
    with connect() as c:
        points = _resolve_text_sources(c, meeting_id, text_items(key_points))
        questions = _resolve_text_sources(c, meeting_id, text_items(open_questions))
        c.execute("DELETE FROM summaries WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM action_items WHERE meeting_id=?", (meeting_id,))
        c.execute("DELETE FROM decisions WHERE meeting_id=?", (meeting_id,))
        c.execute(
            "INSERT INTO summaries (meeting_id, overview, key_points, open_questions, generated_at)"
            " VALUES (?,?,?,?,?)",
            (meeting_id, overview, json.dumps(points, ensure_ascii=False),
             json.dumps(questions, ensure_ascii=False), now),
        )
        c.executemany(
            "INSERT INTO action_items (meeting_id, owner, task, due, source_sec, source_idx)"
            " VALUES (?,?,?,?,?,?)",
            [(meeting_id, a["owner"], a["task"], a["due"], sec(a), a.get("source_idx"))
             for a in action_items],
        )
        c.executemany(
            "INSERT INTO decisions (meeting_id, content, source_sec, source_idx) VALUES (?,?,?,?)",
            [(meeting_id, d["content"], sec(d), d.get("source_idx")) for d in decisions],
        )
        c.execute(
            "UPDATE meetings SET status='done', failed_stage=NULL, error_message=NULL,"
            " updated_at=? WHERE id=?", (now, meeting_id),
        )


def get_result(meeting_id: str) -> dict[str, Any]:
    """逐字稿、摘要（含重點、待確認事項）、待辦、決議。重點與待確認事項一律回傳物件形狀（舊資料的字串在這裡轉接，K6）。"""
    with connect() as c:
        s = c.execute("SELECT overview, key_points, open_questions, edited_by_user FROM summaries"
                      " WHERE meeting_id=?", (meeting_id,)).fetchone()
        items = c.execute(
            f"SELECT {ACTION_COLS} FROM action_items WHERE meeting_id=? ORDER BY id", (meeting_id,)).fetchall()
        decs = c.execute(
            f"SELECT {DECISION_COLS} FROM decisions WHERE meeting_id=? ORDER BY id", (meeting_id,)).fetchall()
    summary = None
    if s is not None:
        summary = {"overview": s["overview"],
                   "key_points": text_items(_load_list(s["key_points"])),
                   "open_questions": text_items(_load_list(s["open_questions"])),   # M02；舊會議為 []
                   "edited_by_user": bool(s["edited_by_user"])}                     # M04：摘要被人工改過（K4 鎖定）
    return {
        "transcript": get_segments(meeting_id),
        "summary": summary,
        "action_items": [action_row(r) for r in items],
        "decisions": [decision_row(r) for r in decs],
    }
