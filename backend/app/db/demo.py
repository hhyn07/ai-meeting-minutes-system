"""M06 示範會議的資料層（規格書 v1.1 §5.8、契約 K1／K5／K6）。

只有一個函式：`insert_demo_meeting()`。會議、逐字稿、摘要、待辦、決議在**同一個交易**內寫入，任何一步失敗
整個回滾——不會留下「有會議、沒有摘要」的半套示範資料（那會讓畫面停在 done 卻沒有內容）。

為什麼不用 `db.create_meeting()` + `db.save_summary()`：
- `create_meeting()` 一律建立 `queued` 的會議且沒有 `is_demo` 參數；示範會議要直接是 `done`（不呼叫 Gemini）。
- `save_summary()` 不寫 `due_date`、`origin`、`is_new`、`edited_by_user`，而示範資料要涵蓋這些欄位（K1）。
不去改那兩個共用函式（S0 的檔案），而是在模組自己的資料層檔案裡寫入——與 `db/editing.py`（M04）、
`db/regenerate.py`（M05）相同的做法。

來源欄位（K5）的內部表示（來源未確認＝-1）只在 db 層處理：呼叫端傳 `source_idx`／`None`，`source_sec`
一律由這裡依該句的 `start_sec` 回填（不採信呼叫端給的秒數）；不存在的句編號視為來源未確認。
本檔不記錄任何逐字稿或摘要內容（H-7）。
"""
import json
from typing import Any, Sequence

from .core import connect, now_iso


def _resolve(idx: Any, starts: dict[int, float], has_timestamps: bool) -> tuple[int | None, float]:
    """(source_idx, 資料庫用的 source_sec)。句編號不存在或不是整數 → (None, -1.0)＝來源未確認。
    沒有時間戳記的會議，source_sec 為 0.0（與 db.summary._resolve_text_sources、llm.resolve_sources 相同）。"""
    if isinstance(idx, bool) or not isinstance(idx, int) or idx not in starts:
        return None, -1.0
    return idx, (float(starts[idx]) if has_timestamps else 0.0)


def _text_items(items: Sequence[dict[str, Any]], starts: dict[int, float], has_timestamps: bool) -> str:
    """重點、待確認事項 → JSON 物件陣列（K6）；source_sec 未確認時存 null（JSON 欄位可以存 null）。"""
    out = []
    for it in items:
        idx, sec = _resolve(it.get("source_idx"), starts, has_timestamps)
        out.append({"text": it["text"], "source_idx": idx, "source_sec": None if idx is None else sec})
    return json.dumps(out, ensure_ascii=False)


def insert_demo_meeting(
    *, id: str, title: str, meeting_date: str, participants: Sequence[str], audio_path: str,
    duration_sec: float | None, has_timestamps: bool, template: str, owner_id: int | None,
    segments: Sequence[dict[str, Any]], overview: str,
    key_points: Sequence[dict[str, Any]], open_questions: Sequence[dict[str, Any]],
    action_items: Sequence[dict[str, Any]], decisions: Sequence[dict[str, Any]],
) -> None:
    """寫入一場 `done`、`is_demo = 1` 的會議與它的全部內容。

    呼叫端（services/demo.py）已把內容整理成固定形狀並驗證過：
    - segments：{start, end, speaker, text}，idx 依序從 0 起算
    - key_points／open_questions：{text, source_idx}
    - action_items：{owner, task, due, due_date, source_idx, is_done, is_new, edited_by_user, origin}
    - decisions：{content, source_idx, is_new, edited_by_user, origin}
    audio_path 為空字串＝沒有音檔（會議以逐字稿建立，`input_type = 'transcript'`）。
    任何例外都會讓整個交易回滾，呼叫端負責刪除已複製的音檔。
    """
    now = now_iso()
    has_audio = bool(audio_path)
    starts = {i: float(s["start"]) for i, s in enumerate(segments)}
    with connect() as c:
        c.execute(
            "INSERT INTO meetings (id, title, meeting_date, participants, audio_path, duration_sec, status,"
            " created_at, updated_at, input_type, keep_audio, want_summary, has_timestamps,"
            " transcript_complete, chunks_total, chunks_done, template, is_demo, owner_id)"
            " VALUES (?,?,?,?,?,?, 'done', ?,?,?, 1, 1, ?, 1, ?, ?, ?, 1, ?)",
            (id, title, meeting_date, json.dumps(list(participants), ensure_ascii=False), audio_path,
             duration_sec, now, now, "audio" if has_audio else "transcript", int(has_timestamps),
             1 if has_audio else 0, 1 if has_audio else 0, template, owner_id),
        )
        c.executemany(
            "INSERT INTO transcript_segments (meeting_id, idx, start_sec, end_sec, speaker, text)"
            " VALUES (?,?,?,?,?,?)",
            [(id, i, s["start"], s["end"], s.get("speaker"), s["text"]) for i, s in enumerate(segments)],
        )
        c.execute(
            "INSERT INTO summaries (meeting_id, overview, key_points, open_questions, generated_at)"
            " VALUES (?,?,?,?,?)",
            (id, overview, _text_items(key_points, starts, has_timestamps),
             _text_items(open_questions, starts, has_timestamps), now),
        )
        for a in action_items:
            idx, sec = _resolve(a.get("source_idx"), starts, has_timestamps)
            c.execute(
                "INSERT INTO action_items (meeting_id, owner, task, due, due_date, is_done, source_sec,"
                " source_idx, edited_by_user, is_new, origin) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (id, a["owner"], a["task"], a.get("due"), a.get("due_date"), int(bool(a.get("is_done"))),
                 sec, idx, int(bool(a.get("edited_by_user"))), int(bool(a.get("is_new"))),
                 a.get("origin", "ai")),
            )
        for d in decisions:
            idx, sec = _resolve(d.get("source_idx"), starts, has_timestamps)
            c.execute(
                "INSERT INTO decisions (meeting_id, content, source_sec, source_idx, edited_by_user,"
                " is_new, origin) VALUES (?,?,?,?,?,?,?)",
                (id, d["content"], sec, idx, int(bool(d.get("edited_by_user"))), int(bool(d.get("is_new"))),
                 d.get("origin", "ai")),
            )
