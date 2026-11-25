"""契約測試 K4（規格書 v1.1 §3.4、§5.7 驗收 8）：鎖定語意。

K4：`edited_by_user = 1` 或 `origin = 'manual'` ＝ 鎖定；待辦的 `is_done`、`is_new` 變更不算內容修改、不造成鎖定。
重新生成（M05）讀這個語意、M04 寫這個語意——**兩邊只透過資料庫欄位溝通**。

這支測試以 fixtures **直接寫 SQL**（不經 M04 的任何端點或函式）建立各種鎖定組合，再跑真正的重新生成，
驗證 K4。因此 M04 的端點、驗證、前端行為怎麼改，只要資料欄位的語意不變，這支就不會變紅；
反過來，如果有人改了欄位語意（或讓 M05 偷偷依賴 M04 的實作），這支會變紅。
"""
import ast
import itertools
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db  # noqa: E402
from app.db import regenerate as store  # noqa: E402
from app.db import summary as summary_db  # noqa: E402
from app.services import merge, regenerate  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app"

SEGMENTS = [{"start": float(i * 5), "end": float(i * 5 + 5), "speaker": "小明", "text": f"第{i}句"} for i in range(4)]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "FAKE_LLM", False)
    db.init_db()
    return tmp_path


def sql(statement, params=()):
    conn = sqlite3.connect(config.db_path())
    try:
        with conn:
            conn.execute(statement, params)
    finally:
        conn.close()


def empty_regeneration(meeting, segments):
    """LLM 這次什麼都沒產出：只有「保留規則」會讓舊項目留下來。"""
    out = SimpleNamespace(overview="新概要", key_points=[SimpleNamespace(text="新重點", source_idx=0)], open_questions=[])
    return out, [], []


def fresh_meeting(mid="k4"):
    db.create_meeting(id=mid, title="K4", meeting_date="2026-11-24", participants=[], audio_path="",
                      duration_sec=20, input_type="transcript", segments=SEGMENTS)
    db.save_summary(mid, "概要", ["重點"], [], [])
    return mid


# 所有 K4 欄位組合：(edited_by_user, origin, is_done, is_new)
COMBOS = list(itertools.product([0, 1], ["ai", "manual"], [0, 1], [0, 1]))


def expected_survives(edited, origin, done) -> bool:
    """K4 加上 §5.7：鎖定項保留；未鎖定的舊 AI 項目沒有對應新項目時刪除，但已完成者保留。is_new 不影響。"""
    locked = bool(edited) or origin == "manual"
    return locked or bool(done)


def test_action_items_survive_exactly_as_k4_says_for_every_field_combination(env):
    mid = fresh_meeting()
    for n, (edited, origin, done, is_new) in enumerate(COMBOS):
        sql("INSERT INTO action_items (meeting_id, owner, task, due, source_sec, source_idx, edited_by_user, is_new,"
            " origin, is_done) VALUES (?, '小明', ?, NULL, -1, NULL, ?, ?, ?, ?)",
            (mid, f"唯一標記{n:02d}", edited, is_new, origin, done))
    store.begin_regeneration(mid)
    assert regenerate.run_regeneration(mid, summarize=empty_regeneration) is True
    kept = {a["task"] for a in db.get_result(mid)["action_items"]}
    for n, (edited, origin, done, is_new) in enumerate(COMBOS):
        survives = f"唯一標記{n:02d}" in kept
        assert survives == expected_survives(edited, origin, done), \
            f"edited_by_user={edited} origin={origin} is_done={done} is_new={is_new}"


def test_decisions_survive_exactly_as_k4_says(env):
    mid = fresh_meeting()
    combos = list(itertools.product([0, 1], ["ai", "manual"], [0, 1]))        # 決議沒有 is_done
    for n, (edited, origin, is_new) in enumerate(combos):
        sql("INSERT INTO decisions (meeting_id, content, source_sec, source_idx, edited_by_user, is_new, origin)"
            " VALUES (?, ?, -1, NULL, ?, ?, ?)", (mid, f"唯一決議{n:02d}", edited, is_new, origin))
    store.begin_regeneration(mid)
    regenerate.run_regeneration(mid, summarize=empty_regeneration)
    kept = {d["content"] for d in db.get_result(mid)["decisions"]}
    for n, (edited, origin, is_new) in enumerate(combos):
        assert (f"唯一決議{n:02d}" in kept) == expected_survives(edited, origin, 0), \
            f"edited_by_user={edited} origin={origin} is_new={is_new}"


def test_toggling_done_or_new_never_locks_content_for_replacement(env):
    """K4：is_done、is_new 不算內容修改。已完成但未鎖定的項目，內容仍可被新結果更新（只是不會被刪除）。"""
    mid = fresh_meeting()
    sql("INSERT INTO action_items (meeting_id, owner, task, due, source_sec, source_idx, is_done, is_new, origin,"
        " edited_by_user) VALUES (?, '小明', '補齊測試資料', NULL, -1, 1, 1, 1, 'ai', 0)", (mid,))
    new = [{"owner": "小華", "task": "補齊測試資料與文件", "due": "下週一", "source_idx": 1, "source_sec": None}]
    store.begin_regeneration(mid)
    regenerate.run_regeneration(mid, summarize=lambda m, s: (empty_regeneration(m, s)[0], new, []))
    [item] = db.get_result(mid)["action_items"]
    assert item["task"] == "補齊測試資料與文件" and item["owner"] == "小華"      # 內容被更新（沒有鎖定）
    assert item["is_done"] is True and item["is_new"] is True                     # 沿用 is_done、is_new


def test_merge_and_m04_agree_on_what_locked_means():
    """M05 的 merge.is_locked 與 M04 的 edit_rules.is_locked 對同樣的資料必須給同樣的答案。"""
    edit_rules = pytest.importorskip("app.services.edit_rules")
    for edited, origin, done, is_new in COMBOS:
        item = {"edited_by_user": bool(edited), "origin": origin, "is_done": bool(done), "is_new": bool(is_new)}
        assert merge.is_locked(item) == edit_rules.is_locked(item), item
    assert merge.is_locked({}) == edit_rules.is_locked({})


def test_the_read_shape_exposes_the_k4_columns():
    """合併讀到的舊項目要帶 K4 欄位；有人把它們從對外欄位拿掉時，這裡先紅，而不是默默變成「全都沒鎖」。"""
    for cols in (summary_db.ACTION_COLS, summary_db.DECISION_COLS):
        names = {c.strip() for c in cols.split(",")}
        assert {"id", "edited_by_user", "is_new", "origin", "source_idx"} <= names
    assert "is_done" in {c.strip() for c in summary_db.ACTION_COLS.split(",")}


# ---------- M05 對 M04 只有軟依賴 ----------

M05_FILES = ("services/merge.py", "services/regenerate.py", "db/regenerate.py", "routes/regenerate.py",
             "plugins/regenerate.py")
M04_NAMES = {"edit_rules", "editing", "items_edit", "summary_edit", "_edit"}


def imported_names(source: str) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            found |= set((node.module or "").split(".")) | {a.name for a in node.names}
        elif isinstance(node, ast.Import):
            for a in node.names:
                found |= set(a.name.split("."))
    return found


def test_m05_files_do_not_import_m04_files():
    """規格：沒有 M04 時 M05 以 fixtures 驗證鎖定語意。M05 的檔案不得匯入 M04 的檔案——移除 M04 後 M05 仍可運作。"""
    for rel in M05_FILES:
        used = imported_names((APP / rel).read_text(encoding="utf-8"))
        assert not used & M04_NAMES, f"{rel} 匯入了 M04 的檔案：{sorted(used & M04_NAMES)}"


def test_the_import_detector_catches_a_violation():
    assert imported_names("from .edit_rules import is_locked") & M04_NAMES
    assert imported_names("from ..db import editing") & M04_NAMES
    assert not imported_names("from .similarity import similar") & M04_NAMES
