"""M06 示範模式的測試（規格書 §5.8 驗收 1～3）。

分層（缺少某些依賴時只跳過需要它的測試，與 test_regenerate.py 相同）：
  A. 示範資料檔與容錯解析：只用標準函式庫。
  B. 載入器與資料層（services/demo.py、db/demo.py）：只用 SQLite 與檔案系統。
  C. 契約測試 test_contract_demo_fixture：欄位涵蓋（SQLite）＋ MeetingOut 驗證與後處理器鏈（需要 pydantic、fastapi）。
  D. 路由函式（直接呼叫）：需要 fastapi。
  E. HTTP（TestClient）：需要 fastapi＋httpx。驗收 1、3 的端到端版本。
"""
import json
import shutil
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db  # noqa: E402
from app.services import demo, edit_rules, maintenance  # noqa: E402

DATA = json.loads(demo.DEMO_JSON.read_text(encoding="utf-8"))


@pytest.fixture()
def env(tmp_path, monkeypatch):
    """沒有金鑰、FAKE_LLM 關閉的環境（驗收 1 的前提）。"""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "FAKE_LLM", False)
    monkeypatch.setattr(config, "DEMO_MODE", True)
    db.init_db()
    return tmp_path


def rows(statement, params=()):
    conn = sqlite3.connect(config.db_path())
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(statement, params)]
    finally:
        conn.close()


# ======================================================================
# A. 示範資料檔
# ======================================================================

def test_fixture_meets_the_spec_minimums():
    """§5.8：逐字稿 ≥ 40 句且有說話者；概要、重點（含來源）、待確認事項、待辦（含一條來源未確認、一條有期限）、決議。"""
    d = demo.read_data()
    assert len(d.segments) >= 40 and d.has_timestamps
    assert all(s["speaker"] for s in d.segments)
    assert d.overview and d.decisions and d.open_questions
    assert d.key_points and all(k["source_idx"] is not None for k in d.key_points)
    assert all(q["source_idx"] is not None for q in d.open_questions)
    assert any(a["source_idx"] is None for a in d.action_items), "需要一條來源未確認的待辦"
    assert any(a["due"] and a["due_in_days"] is not None for a in d.action_items), "需要一條有期限的待辦"
    assert len(d.key_points) <= demo.MAX_KEY_POINTS and len(d.open_questions) <= demo.MAX_OPEN_QUESTIONS


def test_fixture_loads_without_losing_anything():
    """JSON 裡的每個項目都被載入器採用（沒有因為形狀問題被默默略過）。"""
    d = demo.read_data()
    s = DATA["summary"]
    assert len(d.segments) == len(DATA["transcript"])
    assert (len(d.key_points), len(d.open_questions), len(d.action_items), len(d.decisions)) == (
        len(s["key_points"]), len(s["open_questions"]), len(s["action_items"]), len(s["decisions"]))


def test_fixture_timestamps_are_ordered_and_inside_the_audio():
    d = demo.read_data()
    for a, b in zip(d.segments, d.segments[1:]):
        assert a["start"] <= a["end"] <= b["start"]
    assert d.segments[-1]["end"] <= d.duration_sec


def test_every_source_index_points_at_a_real_sentence():
    n = len(DATA["transcript"])
    s = DATA["summary"]
    for name in ("key_points", "open_questions", "action_items", "decisions"):
        for it in s[name]:
            assert it.get("source_idx") is None or 0 <= it["source_idx"] < n, (name, it)


def test_demo_content_is_self_authored_marker():
    """§5.8：內容必須是團隊自編。檔案裡要有說明，且標題不是任何真實會議的名稱（人工把關，這裡只擋「說明被刪掉」）。"""
    assert "自編" in DATA["_note"] and "虛構" in DATA["_note"]


def test_demo_audio_is_30_to_60_seconds():
    if shutil.which("ffprobe") is None:
        pytest.skip("沒有 ffprobe")
    path = demo.DEMO_DIR / DATA["audio"]
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
    seconds = float(out.stdout.strip())
    assert 30 <= seconds <= 60
    assert abs(seconds - DATA["duration_sec"]) < 0.5, "JSON 的 duration_sec 與音檔長度不符"


def test_limits_match_the_modules_they_mirror():
    """載入器的上限必須與 M04、M01 的規則一致，否則示範資料可能在第一次編輯時被驗證擋下。"""
    assert demo.TEXT_MAX == edit_rules.TASK_MAX == edit_rules.CONTENT_MAX == edit_rules.KEY_POINT_TEXT_MAX
    assert demo.OWNER_MAX == edit_rules.OWNER_MAX and demo.DUE_MAX == edit_rules.DUE_MAX
    assert demo.OVERVIEW_MAX == edit_rules.OVERVIEW_MAX and demo.MAX_KEY_POINTS == edit_rules.KEY_POINTS_MAX
    assert demo.UNASSIGNED == edit_rules.UNASSIGNED


def test_limits_match_schemas():
    pytest.importorskip("pydantic")
    from app import schemas
    assert demo.MAX_OPEN_QUESTIONS == schemas.MAX_OPEN_QUESTIONS and demo.UNASSIGNED == schemas.UNASSIGNED


def test_every_demo_item_passes_m04_validation():
    """示範資料的每個欄位都能通過 M04 的欄位驗證（使用者第一次編輯、或儲存原值時不會被擋）。"""
    d = demo.read_data()
    edit_rules.overview(d.overview)
    edit_rules.key_points([{"text": k["text"], "source_idx": k["source_idx"]} for k in d.key_points])
    for a in d.action_items:
        edit_rules.parse_item_patch("action", {"task": a["task"], "owner": a["owner"], "due": a["due"]})
    for x in d.decisions:
        edit_rules.parse_item_patch("decision", {"content": x["content"]})


def test_frontend_demo_data_matches_the_backend_fixture():
    """Mock 模式的示範資料（frontend/src/modules/demo/demoData.ts）必須與後端的 JSON 完全相同。
    前端建置時讀不到後端檔案（Docker 建置內容只有 frontend/），所以內嵌一份，由這個測試防止兩邊漂移。
    只有後端映像（沒有 frontend/ 資料夾）時跳過。"""
    ts = Path(__file__).resolve().parents[2] / "frontend" / "src" / "modules" / "demo" / "demoData.ts"
    if not ts.is_file():
        pytest.skip("沒有 frontend/ 資料夾")
    text = ts.read_text(encoding="utf-8")
    head, tail = "export const DEMO_RAW: DemoRaw = ", ";\n// END_DEMO_RAW"
    assert head in text and tail in text, "demoData.ts 的標記被改動了（DEMO_RAW／END_DEMO_RAW）"
    embedded = json.loads(text.split(head, 1)[1].split(tail, 1)[0])
    assert embedded == DATA, "前端的 demoData.ts 與後端 demo_meeting.json 不一致：請把後端 JSON 整份貼到 DEMO_RAW"


# ---------- 容錯解析 ----------

def minimal(**over):
    raw = {"transcript": [{"text": "第一句", "speaker": "甲", "start": 0, "end": 1}]}
    raw.update(over)
    return raw


def test_unknown_fields_are_ignored_at_every_level():
    raw = minimal(future_field=1, summary={"overview": "概要", "future": [1], "key_points": [
        {"text": "重點", "source_idx": 0, "color": "red"}], "action_items": [{"task": "做事", "priority": "high"}],
        "decisions": [{"content": "決定", "weight": 3}]})
    raw["transcript"][0]["mood"] = "happy"
    d = demo.parse(raw)
    assert d.overview == "概要" and d.key_points[0]["text"] == "重點" and d.action_items[0]["task"] == "做事"


def test_missing_optional_fields_use_defaults():
    d = demo.parse({"transcript": ["只有文字的一句"]})
    assert d.title.endswith(demo.TITLE_SUFFIX) and d.participants == [] and d.template == "general"
    assert d.overview == "" and not (d.key_points or d.open_questions or d.action_items or d.decisions)
    assert d.audio_name is None and d.has_timestamps is False


def test_bad_items_are_skipped_not_fatal():
    d = demo.parse(minimal(summary={
        "key_points": ["好", "", "   ", 5, None, {"text": 3}, {"nope": 1}, {"text": "也好", "source_idx": 99}],
        "action_items": [{"owner": "甲"}, {"task": ""}, "字串待辦", 7, {"task": "有效", "due_in_days": -3, "due_date": "2026-02-31"}],
        "decisions": [{}, {"content": " "}, "字串決議"]}))
    assert [k["text"] for k in d.key_points] == ["好", "也好"] and d.key_points[1]["source_idx"] is None
    assert [a["task"] for a in d.action_items] == ["字串待辦", "有效"]
    assert d.action_items[1]["due_in_days"] is None and d.action_items[1]["due_date"] is None
    assert d.action_items[0]["owner"] == demo.UNASSIGNED
    assert [x["content"] for x in d.decisions] == ["字串決議"]


@pytest.mark.parametrize("raw", [None, [], "x", 3, {}, {"transcript": []}, {"transcript": "abc"},
                                 {"transcript": [{"text": ""}, 5, None, {"speaker": "甲"}]}])
def test_no_usable_transcript_is_unavailable(raw):
    with pytest.raises(demo.DemoUnavailable):
        demo.parse(raw)


def test_corrupt_or_missing_file_is_unavailable(tmp_path):
    with pytest.raises(demo.DemoUnavailable):
        demo.read_data(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(demo.DemoUnavailable):
        demo.read_data(bad)
    bad.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(demo.DemoUnavailable):
        demo.read_data(bad)


def test_times_are_repaired_to_be_monotonic():
    d = demo.parse({"transcript": [{"text": "a", "start": 5, "end": 3}, {"text": "b"}, {"text": "c", "start": 1, "end": 2},
                                   {"text": "d", "start": float("nan")}, {"text": "e", "start": -4, "end": True}]})
    assert d.has_timestamps
    for x, y in zip(d.segments, d.segments[1:]):
        assert x["start"] <= x["end"] <= y["start"]


def test_no_timestamps_means_hash_numbers_meeting():
    d = demo.parse({"transcript": [{"text": "a"}, {"text": "b", "speaker": "甲"}]})
    assert d.has_timestamps is False and all(s["start"] == s["end"] == 0.0 for s in d.segments)
    assert d.duration_sec is None


def test_lists_are_capped_at_product_limits():
    many = [{"text": f"項目 {i}"} for i in range(20)]
    d = demo.parse(minimal(summary={"key_points": many, "open_questions": many}))
    assert len(d.key_points) == demo.MAX_KEY_POINTS and len(d.open_questions) == demo.MAX_OPEN_QUESTIONS


def test_long_and_multiline_text_is_cleaned_and_clipped():
    d = demo.parse(minimal(summary={"overview": "a\nb", "action_items": [
        {"task": "x" * 900, "owner": "y" * 90, "due": "z" * 90}]}))
    a = d.action_items[0]
    assert d.overview == "a b" and len(a["task"]) == demo.TEXT_MAX
    assert len(a["owner"]) == demo.OWNER_MAX and len(a["due"]) == demo.DUE_MAX


def test_title_gets_exactly_one_suffix_and_stays_within_limit():
    assert demo.parse(minimal(title="週會")).title == "週會（示範）"
    assert demo.parse(minimal(title="週會（示範）")).title == "週會（示範）"
    assert demo.parse(minimal(title="（示範）")).title == "示範會議（示範）"
    long = demo.parse(minimal(title="長" * 300)).title
    assert len(long) == config.MAX_TITLE_LEN and long.endswith(demo.TITLE_SUFFIX)


def test_unknown_template_falls_back_to_general():
    assert demo.parse(minimal(template="no-such-template")).template == "general"


@pytest.mark.parametrize("name", ["../secret.mp3", "/etc/passwd", "sub/x.mp3", "demo.exe", "", None, 5])
def test_audio_name_must_be_a_plain_file_in_the_demo_folder(name, tmp_path):
    (tmp_path / "x.mp3").write_bytes(b"x")
    assert demo._audio_source(name, tmp_path) is None


def test_audio_name_accepts_a_real_file_and_rejects_a_missing_one(tmp_path):
    (tmp_path / "x.mp3").write_bytes(b"x")
    assert demo._audio_source("x.mp3", tmp_path) == tmp_path / "x.mp3"
    assert demo._audio_source("missing.mp3", tmp_path) is None


# ======================================================================
# B. 載入器與資料層
# ======================================================================

def load(**kw):
    return demo.load_demo(**kw)


def test_load_creates_a_done_demo_meeting_without_any_key(env):
    mid = load()
    m = db.get_meeting(mid)
    assert m["status"] == "done" and m["is_demo"] is True and m["title"].endswith("（示範）")
    assert m["transcript_complete"] and m["error_message"] is None and m["failed_stage"] is None
    assert m["input_type"] == "audio" and m["keep_audio"] and m["has_timestamps"] and m["template"] == "general"
    assert m["participants"] == DATA["participants"] and m["owner_id"] is None
    assert m["meeting_date"] == date.today().isoformat()


def test_load_does_not_touch_the_llm_layer(env, monkeypatch):
    """不呼叫 Gemini：把所有可能呼叫 Gemini 的入口換成一碰就失敗。"""
    from app.services import gemini
    def boom(*a, **k):
        raise AssertionError("示範載入不得呼叫 Gemini")
    for name in ("generate", "upload", "call", "client"):
        if hasattr(gemini, name):
            monkeypatch.setattr(gemini, name, boom)
    load()


def test_loaded_content_matches_the_fixture(env):
    mid = load()
    r = db.get_result(mid)
    assert len(r["transcript"]) == len(DATA["transcript"]) >= 40
    assert [s["idx"] for s in r["transcript"]] == list(range(len(r["transcript"])))
    assert r["transcript"][0]["speaker"] and r["transcript"][5]["text"] == DATA["transcript"][5]["text"]
    s = r["summary"]
    assert s["overview"] == DATA["summary"]["overview"] and s["edited_by_user"] is False
    assert [k["text"] for k in s["key_points"]] == [k["text"] for k in DATA["summary"]["key_points"]]
    assert len(s["open_questions"]) == len(DATA["summary"]["open_questions"])
    assert len(r["action_items"]) == len(DATA["summary"]["action_items"])
    assert len(r["decisions"]) == len(DATA["summary"]["decisions"])


def test_sources_are_resolved_by_the_server_k5(env):
    """K5：source_sec 由該句 start 回填；來源未確認＝兩者皆 None（資料庫內部的 -1 不外洩）。"""
    mid = load()
    r = db.get_result(mid)
    starts = {s["idx"]: s["start_sec"] for s in r["transcript"]}
    for k in r["summary"]["key_points"] + r["summary"]["open_questions"]:
        assert k["source_sec"] == starts[k["source_idx"]]
    for it in r["action_items"] + r["decisions"]:
        if it["source_idx"] is None:
            assert it["source_sec"] is None
        else:
            assert it["source_sec"] == starts[it["source_idx"]]
    assert sum(1 for a in r["action_items"] if a["source_idx"] is None) == 1
    assert [x["source_sec"] for x in rows("SELECT source_sec FROM action_items WHERE source_idx IS NULL")] == [-1.0]


def test_action_items_cover_due_done_and_default_flags(env):
    mid = load(today=date(2026, 11, 25))
    acts = {a["task"]: a for a in db.get_result(mid)["action_items"]}
    assert acts["填寫並送出學生活動中心大廳的場地申請表"]["due_date"] == "2026-11-28"      # +3 天
    assert acts["完成海報初稿"]["due_date"] == "2026-12-09"                            # +14 天
    assert acts["完成海報初稿"]["due"] == "兩週內"
    assert sum(a["is_done"] for a in acts.values()) == 1
    assert all(a["origin"] == "ai" and not a["edited_by_user"] and not a["is_new"] for a in acts.values())
    assert all(d["origin"] == "ai" and not d["edited_by_user"] and not d["is_new"] for d in db.get_result(mid)["decisions"])


def test_generated_at_is_set_so_regeneration_can_judge_staleness(env):
    from app.db import regenerate as regen
    mid = load()
    assert regen.get_generated_at(mid) and regen.has_summary(mid)


def test_audio_is_copied_per_meeting_and_playable_path_is_inside_audio_dir(env):
    a, b = load(), load()
    pa, pb = Path(db.get_meeting(a)["audio_path"]), Path(db.get_meeting(b)["audio_path"])
    assert pa != pb and pa.is_file() and pb.is_file()
    assert pa.read_bytes() == (demo.DEMO_DIR / DATA["audio"]).read_bytes()
    assert pa.resolve().is_relative_to(config.audio_dir().resolve())      # 與 M03 串流路由的檢查相同


def test_three_loads_give_three_independent_meetings_and_delete_is_isolated(env):
    """驗收 3：載入 3 次得到 3 場獨立會議；刪除其中一場不影響其他。"""
    ids = [load() for _ in range(3)]
    assert len(set(ids)) == 3
    items, total = db.list_meetings(limit=20, offset=0, status=None, owner_id=None)
    assert total == 3 and all(i["is_demo"] for i in items)
    before = {i: db.get_result(i) for i in ids}
    audio = {i: Path(db.get_meeting(i)["audio_path"]) for i in ids}

    path = db.delete_meeting(ids[1])                 # 與 DELETE /api/meetings/{id} 相同的兩步
    Path(path).unlink(missing_ok=True)

    assert db.get_meeting(ids[1]) is None and not audio[ids[1]].exists()
    for i in (ids[0], ids[2]):
        assert db.get_result(i) == before[i] and audio[i].is_file()
    assert db.list_meetings(limit=20, offset=0, status=None, owner_id=None)[1] == 2
    assert rows("SELECT COUNT(*) AS n FROM action_items WHERE meeting_id=?", (ids[1],))[0]["n"] == 0   # 級聯刪除
    # 兩場剩下的內容各自獨立：改其中一場的待辦不影響另一場
    other = db.get_result(ids[2])["action_items"][0]["id"]
    with db.connect() as c:
        c.execute("UPDATE action_items SET task='改過' WHERE id=?", (other,))
    assert db.get_result(ids[0]) == before[ids[0]]


def test_load_without_audio_file_still_works(env, tmp_path):
    mid = load(demo_dir=tmp_path / "empty")
    m = db.get_meeting(mid)
    assert m["input_type"] == "transcript" and m["audio_path"] == "" and m["status"] == "done"
    assert m["chunks_total"] == 0


def test_audio_copy_failure_falls_back_to_no_audio(env, monkeypatch):
    def full_disk(*a, **k):
        raise OSError(28, "No space left")
    monkeypatch.setattr(shutil, "copyfile", full_disk)
    mid = load()
    assert db.get_meeting(mid)["audio_path"] == "" and db.get_meeting(mid)["status"] == "done"
    assert list(config.audio_dir().glob("*")) == []          # 沒有留下半份檔案


def test_database_failure_rolls_back_everything_and_removes_the_audio(env, monkeypatch):
    from app.db import demo as store
    real = store._text_items
    calls = {"n": 0}

    def fail_second(*a, **k):
        calls["n"] += 1
        if calls["n"] == 2:             # 會議、逐字稿、摘要列都已寫入之後才失敗
            raise RuntimeError("boom")
        return real(*a, **k)
    monkeypatch.setattr(store, "_text_items", fail_second)
    with pytest.raises(RuntimeError):
        load()
    assert rows("SELECT COUNT(*) AS n FROM meetings")[0]["n"] == 0
    assert rows("SELECT COUNT(*) AS n FROM transcript_segments")[0]["n"] == 0
    assert rows("SELECT COUNT(*) AS n FROM summaries")[0]["n"] == 0
    assert list(config.audio_dir().glob("*")) == []


def test_owner_id_is_written_for_future_login(env):
    """K3：路由傳 deps.scope().owner_id；M17 啟用登入後，示範會議屬於載入的人。"""
    mid = load(owner_id=7)
    assert db.get_meeting(mid)["owner_id"] == 7
    assert db.list_meetings(limit=5, offset=0, status=None, owner_id=7)[1] == 1
    assert db.list_meetings(limit=5, offset=0, status=None, owner_id=8)[1] == 0


def test_demo_meeting_survives_startup_repair_and_orphan_cleanup(env):
    mid = load()
    audio = Path(db.get_meeting(mid)["audio_path"])
    assert db.repair_interrupted() == 0
    assert maintenance.cleanup_orphans() == 0 and audio.is_file()
    assert db.get_meeting(mid)["status"] == "done"


def test_logs_contain_no_transcript_or_summary_text(env, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    load()
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert text and all(s["text"] not in text for s in DATA["transcript"])
    assert DATA["summary"]["overview"] not in text


def test_editing_a_demo_item_works_through_the_m04_data_layer(env):
    """驗收 1（編輯）：示範資料第一次編輯不被驗證擋下，且依 K4 鎖定。"""
    from app.db import editing
    mid = load()
    a = db.get_result(mid)["action_items"][0]
    changes = edit_rules.parse_item_patch("action", {"task": a["task"] + "（改）"})
    got = editing.update_item("action", mid, a["id"], lambda cur: edit_rules.plan_update("action", cur, changes))
    assert got["task"].endswith("（改）") and got["edited_by_user"] is True
    d = db.get_result(mid)["decisions"][0]
    assert editing.update_item("decision", mid, d["id"], lambda cur: edit_rules.plan_update(
        "decision", cur, edit_rules.parse_item_patch("decision", {"content": "新決議"})))["content"] == "新決議"
    assert editing.add_action(mid, task="手動新增", owner="未指定", due=None, due_date=None)["origin"] == "manual"


def test_export_model_includes_every_section(env):
    from app.services.export_model import ExportModel
    mid = load()
    m = ExportModel.load(db.get_meeting(mid))
    assert len(m.transcript) >= 40 and m.key_points and m.open_questions and m.action_items and m.decisions
    from app.services import export
    md = export.build_markdown(m.meeting, m.as_result())
    assert "成果展" in md and "待確認" in md


# ======================================================================
# C. 契約測試 test_contract_demo_fixture
# ======================================================================

# 示範資料「刻意不涵蓋」的資料庫欄位與原因。新增欄位的模組必須二選一：讓示範資料涵蓋它，或在這裡寫明為什麼不用。
# 否則下面的測試會失敗——這就是規格書要求的「任何模組新增欄位而示範資料沒跟上，這支測試會失敗」。
EXEMPT = {
    ("meetings", "failed_stage"): "done 的會議沒有失敗階段",
    ("meetings", "error_message"): "done 的會議沒有錯誤；重新生成失敗時才寫入（M05）",
    ("meetings", "audio_deleted_at"): "使用者刪除音檔時才寫入",
    ("meetings", "input_type"): "示範會議有音檔，值就是預設的 audio（沒有音檔時載入器會改用 transcript）",
    ("meetings", "keep_audio"): "預設值 1 就是示範要的值（保留音檔）",
    ("meetings", "want_summary"): "預設值 1 就是示範要的值（已有摘要）",
    ("meetings", "has_timestamps"): "預設值 1 就是示範要的值；沒有時間戳記的情境由載入器的容錯測試涵蓋",
    ("meetings", "template"): "目前只登記 general（預設值）；M07 登記更多模板後可改為涵蓋",
    ("meetings", "transcript_edited_at"): "M08 編輯逐字稿時才寫入",
    ("meetings", "owner_id"): "M17 登入後才有擁有者；載入時已傳入 deps.scope().owner_id",
    ("meetings", "series_id"): "M16 系列會議",
    ("transcript_segments", "edited"): "M08 編輯逐字稿時才寫入",
    ("transcript_segments", "original_text"): "M08 編輯逐字稿時才寫入",
    ("summaries", "edited_by_user"): "人工編輯摘要後才為 1（K4）",
    ("action_items", "edited_by_user"): "人工編輯後才為 1（K4）",
    ("action_items", "is_new"): "重新生成新增的項目才為 1（M05）",
    ("action_items", "origin"): "手動新增才是 manual；示範內容是 AI 產生的（預設 ai）",
    ("decisions", "edited_by_user"): "人工編輯後才為 1（K4）",
    ("decisions", "is_new"): "重新生成新增的項目才為 1（M05）",
    ("decisions", "origin"): "手動新增才是 manual；示範內容是 AI 產生的（預設 ai）",
}
TABLES = ("meetings", "transcript_segments", "summaries", "action_items", "decisions")


def _default(raw):
    """PRAGMA table_info 的預設值字串 → Python 值。"""
    if raw is None:
        return None
    raw = str(raw)
    return raw.strip("'") if raw.startswith("'") else (float(raw) if "." in raw else int(raw))


def column_gaps(mid):
    """示範會議沒有涵蓋的資料庫欄位：該表所有列的值都等於預設值（無預設值者＝都是 NULL），且不在 EXEMPT。"""
    gaps = []
    conn = sqlite3.connect(config.db_path())
    conn.row_factory = sqlite3.Row
    try:
        for table in TABLES:
            where = "id=?" if table == "meetings" else "meeting_id=?"
            data = [dict(r) for r in conn.execute(f"SELECT * FROM {table} WHERE {where}", (mid,))]
            for col in conn.execute(f"PRAGMA table_info({table})").fetchall():
                name, dflt = col["name"], _default(col["dflt_value"])
                if (table, name) in EXEMPT:
                    continue
                if not any(r[name] is not None and r[name] != dflt for r in data):
                    gaps.append(f"{table}.{name}")
    finally:
        conn.close()
    return gaps


def test_contract_demo_fixture_covers_every_database_column(env):
    """示範資料涵蓋所有資料庫欄位（除了 EXEMPT 寫明原因的）。新欄位沒跟上時，這裡會列出欄位名稱。"""
    mid = load()
    gaps = column_gaps(mid)
    assert not gaps, ("示範資料（app/demo/demo_meeting.json、db/demo.py）沒有涵蓋這些欄位：" + "、".join(gaps)
                      + "。請讓示範資料涵蓋它，或在 EXEMPT 寫明為什麼不需要。")


def test_contract_gap_detector_catches_a_new_column(env):
    """偵測器本身有效：新增一個沒有人填的欄位，必須被抓到（避免規則寫錯而永遠通過）。"""
    mid = load()
    assert column_gaps(mid) == []
    conn = sqlite3.connect(config.db_path())
    with conn:
        conn.execute("ALTER TABLE action_items ADD COLUMN brand_new_field INTEGER NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE meetings ADD COLUMN another_field TEXT")
    conn.close()
    assert column_gaps(mid) == ["meetings.another_field", "action_items.brand_new_field"]


def test_contract_exempt_list_has_no_stale_entries(env):
    """EXEMPT 裡的欄位必須真的存在（欄位被移除或改名時提醒清理，避免清單越積越多）。"""
    conn = sqlite3.connect(config.db_path())
    try:
        existing = {(t, c[1]) for t in TABLES for c in conn.execute(f"PRAGMA table_info({t})")}
    finally:
        conn.close()
    assert not set(EXEMPT) - existing


@pytest.fixture()
def full_app(env):
    """完整的應用（基線與所有外掛都登記）。外掛匯入失敗只會被記錄，所以下面的測試會再確認登記鏈完整。"""
    pytest.importorskip("pydantic")
    pytest.importorskip("fastapi")
    from app import main
    main.create_app()
    return main


def _llm_output(mid):
    from app.schemas import LLMOutput
    r = db.get_result(mid)
    return LLMOutput.model_validate({
        "overview": r["summary"]["overview"],
        "key_points": [{"text": k["text"], "source_idx": k["source_idx"]} for k in r["summary"]["key_points"]],
        "open_questions": [{"text": k["text"], "source_idx": k["source_idx"]} for k in r["summary"]["open_questions"]],
        "action_items": [{"owner": a["owner"], "task": a["task"], "due": a["due"], "source_idx": a["source_idx"]}
                         for a in r["action_items"]],
        "decisions": [{"content": d["content"], "source_idx": d["source_idx"]} for d in r["decisions"]]})


def test_contract_demo_fixture_passes_every_registered_postprocessor(full_app):
    """§5.8 驗收 2：示範資料通過所有已註冊後處理器的檢查——整條鏈跑完，內容一個字都沒變。

    「沒變」的意義：負責人都有依據、期限在逐字稿找得到、沒有重複項目、來源句編號都存在。
    之後任何模組新增後處理規則（例：M13a 的 due_date、M01 加嚴規則），示範資料不符合就會在這裡失敗。"""
    from app import hooks
    mid = demo.load_demo()
    meeting = db.get_meeting(mid)
    orders = set(hooks._state["postprocessors"])
    assert {100, 200, 300} <= orders, f"後處理器沒有登記完整（只有 {sorted(orders)}），外掛可能匯入失敗"
    ctx = hooks.Ctx(meeting=meeting, segments=db.get_segments(mid), has_timestamps=meeting["has_timestamps"],
                    participants=list(meeting["participants"]))
    before = _llm_output(mid)
    after = hooks.run_postprocessors(before, ctx)
    assert after.model_dump() == before.model_dump()


def test_contract_demo_fixture_validates_as_meeting_out(full_app):
    """示範會議的 GET 回應通過 MeetingOut；is_demo 為 true；沒有「來源未確認過多」橫幅。"""
    from app.routes import meetings_core
    from app.schemas import MeetingOut
    mid = demo.load_demo()
    payload = meetings_core.get_meeting(mid)
    out = MeetingOut.model_validate(payload)
    assert out.is_demo is True and out.status == "done" and out.audio_available is True
    assert len(out.transcript) >= 40 and out.summary and out.summary.open_questions
    assert any(a.source_idx is None for a in out.action_items)
    ratio = payload.get("unverified_ratio")
    assert ratio is not None and ratio <= 0.5, "示範資料不該一載入就出現「來源未確認過多」的提示"
    assert payload["generated_at"] and payload["summary_stale"] is False


def test_contract_demo_fixture_covers_every_response_field(full_app):
    """回應模型的每個欄位（含擴充點加的欄位）都出現在示範會議的回應中；沒有「悄悄缺欄位」。"""
    from app import schemas
    from app.routes import meetings_core
    mid = demo.load_demo()
    p = meetings_core.get_meeting(mid)
    missing = [f for f in schemas.MeetingOut.model_fields if f not in p]
    missing += [f"summary.{f}" for f in schemas.SummaryOut.model_fields if f not in p["summary"]]
    missing += [f"action_items.{f}" for f in schemas.ActionItemOut.model_fields if f not in p["action_items"][0]]
    missing += [f"decisions.{f}" for f in schemas.DecisionOut.model_fields if f not in p["decisions"][0]]
    missing += [f"transcript.{f}" for f in schemas.Segment.model_fields if f not in p["transcript"][0]]
    assert not missing, f"示範會議的回應缺少欄位：{missing}"


# ======================================================================
# D. 路由函式（直接呼叫；需要 fastapi）
# ======================================================================

@pytest.fixture()
def routes(env):
    pytest.importorskip("fastapi")
    pytest.importorskip("pydantic")
    from app.routes import demo as demo_routes
    return demo_routes


def test_route_status_follows_demo_mode(routes, monkeypatch):
    assert routes.demo_status() == {"enabled": True}
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert routes.demo_status() == {"enabled": False}


def test_config_default_is_off_and_env_example_is_on():
    """規格：程式預設 false；.env.example 預設 true。"""
    src = (Path(config.__file__)).read_text(encoding="utf-8")
    assert '_bool("DEMO_MODE")' in src and "DEMO_MODE" in src
    example = (Path(__file__).resolve().parents[2] / ".env.example").read_text(encoding="utf-8")
    assert any(line.strip() == "DEMO_MODE=true" for line in example.splitlines())


def test_route_post_is_refused_when_demo_mode_is_off(routes, monkeypatch):
    from app.errors import AppError
    monkeypatch.setattr(config, "DEMO_MODE", False)
    with pytest.raises(AppError) as e:
        routes.load_demo_meeting()
    assert (e.value.status, e.value.code) == (403, "DEMO_DISABLED")
    assert rows("SELECT COUNT(*) AS n FROM meetings")[0]["n"] == 0


def test_route_post_loads_one_new_meeting_each_time(routes):
    a, b = routes.load_demo_meeting(), routes.load_demo_meeting()
    assert a["status"] == "done" and a["id"] != b["id"]
    assert rows("SELECT COUNT(*) AS n FROM meetings WHERE is_demo=1")[0]["n"] == 2


def test_route_reports_unavailable_data_without_leaking_details(routes, monkeypatch):
    from app.errors import AppError
    monkeypatch.setattr(demo, "DEMO_JSON", Path("/nonexistent/demo.json"))
    with pytest.raises(AppError) as e:
        routes.load_demo_meeting()
    assert (e.value.status, e.value.code) == (500, "DEMO_UNAVAILABLE") and "nonexistent" not in e.value.message


def test_route_uses_the_request_scope(routes, monkeypatch):
    from app import deps
    monkeypatch.setattr(deps, "scope", lambda: deps.Scope(owner_id=5))
    mid = routes.load_demo_meeting()["id"]
    assert db.get_meeting(mid)["owner_id"] == 5


def test_demo_routes_pass_the_k3_access_contract():
    """routes/demo.py 不直接呼叫 db.get_meeting（K3）。"""
    import test_contract_access as k3
    p = Path(demo.__file__).resolve().parents[1] / "routes" / "demo.py"
    assert k3.violations(p.read_text(encoding="utf-8"), "routes/demo.py") == []


# ======================================================================
# E. HTTP（TestClient；需要 fastapi＋httpx）
# ======================================================================

@pytest.fixture()
def client(env):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


def test_http_acceptance_1_full_operation_without_a_key(client):
    """驗收 1：沒有金鑰、FAKE_LLM 關閉，一鍵載入後可檢視、點來源、編輯、匯出、刪除。"""
    assert client.get("/api/health").json()["llm_configured"] is False
    assert client.get("/api/demo").json() == {"enabled": True}
    r = client.post("/api/demo")
    assert r.status_code == 201 and r.json()["status"] == "done"
    mid = r.json()["id"]

    # 檢視
    m = client.get(f"/api/meetings/{mid}").json()
    assert m["is_demo"] is True and m["status"] == "done" and len(m["transcript"]) >= 40
    assert m["audio_available"] is True
    # 點來源：來源句存在，且有時間
    a = next(x for x in m["action_items"] if x["source_idx"] is not None)
    assert m["transcript"][a["source_idx"]]["start_sec"] == a["source_sec"]
    # 播放音檔（M03 的 Range 串流）
    part = client.get(f"/api/meetings/{mid}/audio", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
    # 編輯（M04）：改待辦、勾選、改概要
    item_url = f"/api/meetings/{mid}/action-items/{a['id']}"
    assert client.patch(item_url, json={"task": "改過的待辦"}).json()["edited_by_user"] is True
    assert client.patch(item_url, json={"is_done": True}).json()["is_done"] is True
    # 匯出
    md = client.get(f"/api/meetings/{mid}/export.md")
    assert md.status_code == 200 and "改過的待辦" in md.text
    assert client.get(f"/api/meetings/{mid}/transcript.txt").status_code == 200
    assert client.get(f"/api/meetings/{mid}/transcript.srt").status_code == 200
    # 刪除
    audio_path = Path(db.get_meeting(mid)["audio_path"])
    assert client.delete(f"/api/meetings/{mid}").status_code == 204
    assert client.get(f"/api/meetings/{mid}").status_code == 404 and not audio_path.exists()


def test_http_acceptance_3_three_loads_are_independent(client):
    ids = [client.post("/api/demo").json()["id"] for _ in range(3)]
    assert len(set(ids)) == 3
    listing = client.get("/api/meetings").json()
    assert listing["total"] == 3 and all(i["is_demo"] and i["status"] == "done" for i in listing["items"])
    assert client.delete(f"/api/meetings/{ids[0]}").status_code == 204
    for i in ids[1:]:
        m = client.get(f"/api/meetings/{i}").json()
        assert m["status"] == "done" and len(m["transcript"]) >= 40
        assert client.get(f"/api/meetings/{i}/audio", headers={"Range": "bytes=0-9"}).status_code == 206
    assert client.get("/api/meetings").json()["total"] == 2


def test_http_disabled_mode(client, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert client.get("/api/demo").json() == {"enabled": False}
    r = client.post("/api/demo")
    assert r.status_code == 403 and r.json()["error"]["code"] == "DEMO_DISABLED"
    assert client.get("/api/meetings").json()["total"] == 0


def test_http_regenerate_without_key_fails_gracefully_and_keeps_content(client):
    """沒有金鑰時按「重新產生」：資料完全不變、回到 done、error_message 說明原因（M05 K7）。"""
    import time
    mid = client.post("/api/demo").json()["id"]
    before = client.get(f"/api/meetings/{mid}").json()
    assert client.post(f"/api/meetings/{mid}/regenerate").status_code == 202
    for _ in range(100):
        m = client.get(f"/api/meetings/{mid}").json()
        if m["status"] == "done" and m["error_message"]:
            break
        time.sleep(0.1)
    assert m["status"] == "done" and m["error_message"]
    for k in ("transcript", "summary", "action_items", "decisions"):
        assert m[k] == before[k]


def test_http_openapi_has_demo_routes_and_keeps_existing_ones(client):
    from app.main import app
    paths = app.openapi()["paths"]
    assert set(paths["/api/demo"]) >= {"get", "post"}
    assert "/api/meetings/{meeting_id}" in paths
