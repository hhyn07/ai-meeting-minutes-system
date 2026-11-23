"""M02 的端到端測試：外掛由應用程式自動載入 → 管線 → GET /api/meetings/{id} → 匯出。

純函式、schema、儲存與匯出排版的測試在 test_open_questions.py；這裡只驗證「接上 HTTP 之後」的行為
（需要 FastAPI）。驗收條件對照見 docs/modules/M02/PR1-open-questions.md。
"""
import sqlite3
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db, hooks, main  # noqa: E402
from app.services import fake_llm, llm  # noqa: E402
from app.services import open_questions as oq  # noqa: E402

from helpers import good_output  # noqa: E402

# 5 句逐字稿（時間：1、5、9、14、20 秒）
SEG_TEXT = "\n".join([
    "[00:01] 小明：今天確認專題進度",
    "[00:05] 小華：前端這週完成初版",
    "[00:09] 小明：部署用 Docker 還是直接裝，還沒有結論",
    "[00:14] 小華：預算上限也要再確認",
    "[00:20] 小明：好的，今天先到這裡",
])
STARTS = {0: 1.0, 1: 5.0, 2: 9.0, 3: 14.0, 4: 20.0}

EIGHT = ["預算上限是多少", "誰負責對外窗口", "上線日期是否能提前", "是否需要資安審查",
         "測試環境何時就緒", "文件要用中文還是英文", "是否採購新設備", "合約何時續約"]


def item(text, idx=None):
    return {"text": text, "source_idx": idx}


@pytest.fixture(autouse=True)
def isolated_hooks():
    saved = hooks.snapshot()
    yield
    hooks.restore(saved)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "FAKE_LLM", False)
    db.init_db()
    return TestClient(main.app)


@pytest.fixture()
def fake_client(tmp_path, monkeypatch):
    """FAKE_LLM 開、沒有金鑰；不 mock llm，走真的程式路徑。"""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "FAKE_LLM", True)
    db.init_db()
    return TestClient(main.app)


def _wait(client, mid):
    m = {}
    for _ in range(100):
        m = client.get(f"/api/meetings/{mid}").json()
        if m.get("status") in ("done", "failed", "transcribed"):
            return m
        time.sleep(0.05)
    return m


def _run(client, monkeypatch, output, text=SEG_TEXT):
    monkeypatch.setattr(llm, "summarize", lambda t, participants=None, **kw: output)
    mid = client.post("/api/meetings", data={"transcript_text": text}).json()["id"]
    return mid, _wait(client, mid)


# ---------- 登記 ----------

def test_plugin_is_loaded_by_the_app():
    assert oq.prompt_rule in hooks._state["prompt_rules"]
    assert hooks._state["postprocessors"][350] is oq.dedupe_text_items
    assert 100 in hooks._state["postprocessors"] and 200 in hooks._state["postprocessors"]   # 基線與 M01 仍在


def test_plugin_module_is_auto_imported_by_load_plugins():
    assert "open_questions" in main.load_plugins()


# ---------- 驗收 1～4（經由 API） ----------

def test_acceptance_1_all_sources_valid_via_fake_llm(fake_client):
    """§5.4 驗收 1：FAKE_LLM 的範例會議，四種清單的 source_idx 都存在、source_sec 等於該句 start_sec。"""
    n = len(fake_llm.stt_items())
    text = "\n".join(f"[00:{i * 5:02d}] 第 {i} 句" for i in range(n))
    mid = fake_client.post("/api/meetings", data={"transcript_text": text}).json()["id"]
    m = _wait(fake_client, mid)
    assert m["status"] == "done", m.get("error_message")
    starts = {s["idx"]: s["start_sec"] for s in m["transcript"]}
    groups = {"key_points": m["summary"]["key_points"], "open_questions": m["summary"]["open_questions"],
              "action_items": m["action_items"], "decisions": m["decisions"]}
    for name, rows in groups.items():
        assert rows, f"{name} 不應為空"
        for r in rows:
            assert r["source_idx"] in starts and r["source_sec"] == starts[r["source_idx"]], (name, r)


def test_acceptance_2_short_meeting_with_one_key_point_succeeds(client, monkeypatch):
    mid, m = _run(client, monkeypatch, good_output(key_points=[item("唯一的重點", 1)], open_questions=[]))
    assert m["status"] == "done"
    assert m["summary"]["key_points"] == [{"text": "唯一的重點", "source_idx": 1, "source_sec": 5.0}]
    assert m["summary"]["open_questions"] == []


def test_acceptance_3_eight_open_questions_keep_five_status_done(client, monkeypatch):
    out = good_output(open_questions=[item(t, i % 5) for i, t in enumerate(EIGHT)])
    mid, m = _run(client, monkeypatch, out)
    assert m["status"] == "done" and m["error_message"] is None
    qs = m["summary"]["open_questions"]
    assert [q["text"] for q in qs] == EIGHT[:5]
    assert all(q["source_sec"] == STARTS[q["source_idx"]] for q in qs)


def test_acceptance_4_legacy_meeting_renders_without_open_questions(client, monkeypatch):
    mid, _ = _run(client, monkeypatch, good_output(open_questions=[item("要確認", 2)]))
    conn = sqlite3.connect(config.db_path())               # 把這場會議還原成 v0.3 以前的資料形狀
    with conn:
        conn.execute("UPDATE summaries SET key_points=?, open_questions='[]' WHERE meeting_id=?", ('["舊重點"]', mid))
    conn.close()
    m = client.get(f"/api/meetings/{mid}").json()
    assert m["status"] == "done"
    assert m["summary"]["open_questions"] == []
    assert m["summary"]["key_points"] == [{"text": "舊重點", "source_idx": None, "source_sec": None}]
    assert "待確認事項" not in client.get(f"/api/meetings/{mid}/export.md").text


# ---------- API 形狀 ----------

def test_response_shape_has_objects_for_key_points_and_open_questions(client, monkeypatch):
    out = good_output(key_points=[item("重點", 0)], open_questions=[item("待確認", 3), item("沒來源", None)])
    _, m = _run(client, monkeypatch, out)
    assert m["summary"]["open_questions"] == [
        {"text": "待確認", "source_idx": 3, "source_sec": 14.0},
        {"text": "沒來源", "source_idx": None, "source_sec": None}]
    # M04 契約變更（docs/changes/2026-11-23-m04-item-fields-and-patch.md）：summary 多了 edited_by_user（K4 鎖定）
    assert set(m["summary"]) == {"overview", "key_points", "open_questions", "edited_by_user"}
    assert m["summary"]["edited_by_user"] is False


def test_hallucinated_source_idx_is_unconfirmed_not_an_error(client, monkeypatch):
    out = good_output(key_points=[item("亂編來源", 500)], open_questions=[item("也是", 999)])
    _, m = _run(client, monkeypatch, out)
    assert m["status"] == "done"
    assert m["summary"]["key_points"][0]["source_idx"] is None and m["summary"]["key_points"][0]["source_sec"] is None
    assert m["summary"]["open_questions"][0]["source_sec"] is None


def test_summary_is_absent_and_no_error_while_not_done(client, monkeypatch):
    monkeypatch.setattr(llm, "summarize", lambda *a, **k: good_output())
    mid = client.post("/api/meetings", data={"transcript_text": SEG_TEXT, "summarize": "false"}).json()["id"]
    m = _wait(client, mid)
    assert m["status"] == "transcribed" and m.get("summary") is None


def test_meetings_without_open_questions_in_llm_output_still_work(client, monkeypatch):
    """模型完全省略 open_questions（欄位缺漏）也能完成。"""
    raw = ('{"overview":"o","key_points":["只有字串的重點"],"action_items":[],"decisions":[]}')
    monkeypatch.setattr(llm, "summarize", lambda *a, **k: llm.LLMOutput.model_validate_json(raw))
    mid = client.post("/api/meetings", data={"transcript_text": SEG_TEXT}).json()["id"]
    m = _wait(client, mid)
    assert m["status"] == "done" and m["summary"]["open_questions"] == []
    assert m["summary"]["key_points"] == [{"text": "只有字串的重點", "source_idx": None, "source_sec": None}]


# ---------- 匯出 ----------

def test_markdown_export_contains_open_questions_block(client, monkeypatch):
    out = good_output(key_points=[item("重點", 1)], open_questions=[item("部署方式要再確認", 2), item("預算上限", 3)])
    mid, _ = _run(client, monkeypatch, out)
    r = client.get(f"/api/meetings/{mid}/export.md")
    assert r.status_code == 200
    md = r.text
    assert "## 待確認事項\n- 部署方式要再確認（00:09）\n- 預算上限（00:14）\n" in md
    assert md.index("### 重點") < md.index("## 待確認事項") < md.index("## 待辦事項")


def test_markdown_export_without_open_questions_has_no_block(client, monkeypatch):
    mid, _ = _run(client, monkeypatch, good_output(open_questions=[]))
    assert "待確認事項" not in client.get(f"/api/meetings/{mid}/export.md").text


def test_generic_export_endpoint_still_requires_done(client, monkeypatch):
    monkeypatch.setattr(llm, "summarize", lambda *a, **k: good_output())
    mid = client.post("/api/meetings", data={"transcript_text": SEG_TEXT, "summarize": "false"}).json()["id"]
    _wait(client, mid)
    assert client.get(f"/api/meetings/{mid}/export.md").status_code == 409


# ---------- 隔離與日誌 ----------

def test_m02_postprocessor_crash_does_not_fail_the_meeting(client, monkeypatch):
    def boom(out, ctx):
        raise RuntimeError("機密逐字稿內容")
    hooks._state["postprocessors"][350] = boom
    _, m = _run(client, monkeypatch, good_output(open_questions=[item("q", 1)]))
    assert m["status"] == "done" and len(m["summary"]["open_questions"]) == 1


def test_no_content_in_logs_or_error_message(client, monkeypatch, caplog):
    secret = "機密預算八千萬"
    out = good_output(key_points=[item(secret, 1)], open_questions=[item(secret + "要確認嗎", 2)])
    with caplog.at_level("DEBUG"):
        _, m = _run(client, monkeypatch, out)
    assert m["status"] == "done"
    assert secret not in " ".join(r.getMessage() for r in caplog.records)
