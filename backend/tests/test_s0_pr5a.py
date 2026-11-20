"""S0-A PR 5a：FAKE_LLM 開發開關（§3.2、§5.1 驗收 5）、summaries.generated_at（K1）、
建立與 PATCH 時的 template 欄位與驗證（K1、S0A-009）。"""
import shutil
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from app import config, db, hooks
from app.main import app
from app.schemas import LLMOutput
from app.services import fake_llm, gemini, llm, stt

from helpers import good_output, make_wav

HAS_FFMPEG = shutil.which("ffmpeg") is not None


@pytest.fixture(autouse=True)
def isolated_hooks():
    saved = hooks.snapshot()
    yield
    hooks.restore(saved)


@pytest.fixture()
def fake_client(tmp_path, monkeypatch):
    """FAKE_LLM 開、沒有金鑰；不 mock stt／llm，走真的程式路徑。"""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "FAKE_LLM", True)
    db.init_db()
    return TestClient(app)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output())
    db.init_db()
    return TestClient(app)


def _wait(c, mid, states=("done", "failed", "transcribed")):
    for _ in range(100):
        m = c.get(f"/api/meetings/{mid}").json()
        if m.get("status") in states:
            return m
        time.sleep(0.05)
    return m


# ---------- FAKE_LLM ----------

def test_fake_sample_is_valid_and_sources_point_into_sample_transcript():
    out = fake_llm.summary_output()
    assert isinstance(out, LLMOutput)
    n = len(fake_llm.stt_items())
    sources = [a.source_idx for a in out.action_items] + [d.source_idx for d in out.decisions]
    assert out.action_items and out.decisions and all(i is not None and 0 <= i < n for i in sources)


def test_fake_stt_spreads_sample_over_the_chunk(monkeypatch):
    monkeypatch.setattr(config, "FAKE_LLM", True)
    segs = stt.transcribe_chunk(None, offset=600.0, duration=60.0)   # 不讀檔
    texts = [s["text"] for s in segs]
    assert texts == [i.text for i in fake_llm.stt_items()]
    starts = [s["start"] for s in segs]
    assert starts == sorted(starts) and starts[0] == 600.0 and all(600.0 <= s <= 660.0 for s in starts)


def test_fake_never_calls_gemini(monkeypatch):
    monkeypatch.setattr(config, "FAKE_LLM", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")

    def boom(*a, **kw):
        raise AssertionError("FAKE_LLM 時不應建立 Gemini 用戶端")
    monkeypatch.setattr(gemini, "make_client", boom)
    assert llm.summarize("[#0] 你好").overview
    assert stt.transcribe_chunk(None, 0.0, 10.0)


def test_fake_off_still_requires_key(monkeypatch):
    monkeypatch.setattr(config, "FAKE_LLM", False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    with pytest.raises(gemini.GeminiError):
        llm.summarize("[#0] 你好")


def test_health_reports_fake_llm(fake_client, monkeypatch):
    h = fake_client.get("/api/health").json()
    assert h["fake_llm"] is True and h["llm_configured"] is False
    monkeypatch.setattr(config, "FAKE_LLM", False)
    assert fake_client.get("/api/health").json()["fake_llm"] is False


def test_fake_transcript_input_reaches_done_without_key(fake_client):
    text = "\n".join(f"[00:{i * 5:02d}] 第 {i} 句" for i in range(10))
    mid = fake_client.post("/api/meetings", data={"transcript_text": text}).json()["id"]
    m = _wait(fake_client, mid)
    assert m["status"] == "done", m.get("error_message")
    assert m["summary"]["overview"] == fake_llm.summary_output().overview
    assert all(a["source_idx"] is not None for a in m["action_items"])


@pytest.mark.skipif(not HAS_FFMPEG, reason="需要 ffmpeg（請在 Docker 內執行）")
def test_acceptance_5_fake_audio_reaches_done_without_key(fake_client, tmp_path):
    """§5.1 驗收 5：FAKE_LLM=true 且無金鑰時，音檔輸入可走完到 done。"""
    p = tmp_path / "a.wav"
    make_wav(p, 3)
    r = fake_client.post("/api/meetings", files={"file": ("a.wav", p.read_bytes(), "audio/wav")})
    assert r.status_code == 201
    m = _wait(fake_client, r.json()["id"])
    assert m["status"] == "done", m.get("error_message")
    assert [s["text"] for s in m["transcript"]] == [i.text for i in fake_llm.stt_items()]
    srcs = {s["idx"]: s["start_sec"] for s in m["transcript"]}
    for a in m["action_items"]:
        assert a["source_sec"] == srcs[a["source_idx"]]   # 來源由伺服器依句子回填（K5）


# ---------- generated_at ----------

def _generated_at(mid):
    conn = sqlite3.connect(config.db_path())
    try:
        return conn.execute("SELECT generated_at FROM summaries WHERE meeting_id=?", (mid,)).fetchone()[0]
    finally:
        conn.close()


def test_generated_at_written_on_summary_and_refreshed_on_resave(client, monkeypatch):
    mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 你好"}).json()["id"]
    assert _wait(client, mid)["status"] == "done"
    first = _generated_at(mid)
    assert first and first.endswith("+00:00")
    monkeypatch.setattr(db.summary, "now_iso", lambda: "2099-01-01T00:00:00+00:00")
    db.save_summary(mid, "o", ["k"], [], [])
    assert _generated_at(mid) == "2099-01-01T00:00:00+00:00"


# ---------- template ----------

def test_template_defaults_to_general(client):
    mid = client.post("/api/meetings", data={"transcript_text": "你好"}).json()["id"]
    assert _wait(client, mid)["template"] == "general"
    mid2 = client.post("/api/meetings", data={"transcript_text": "你好", "template": "  "}).json()["id"]
    assert client.get(f"/api/meetings/{mid2}").json()["template"] == "general"


def test_template_must_be_registered_on_create(client):
    r = client.post("/api/meetings", data={"transcript_text": "你好", "template": "weekly"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "general" in r.json()["error"]["message"]
    assert client.get("/api/meetings").json()["total"] == 0          # 驗證失敗不會建立會議
    hooks.register_template("weekly", "週會", "", "依本週進度整理")
    r = client.post("/api/meetings", data={"transcript_text": "你好", "template": "weekly"})
    assert r.status_code == 201
    assert _wait(client, r.json()["id"])["template"] == "weekly"


def test_template_patch(client):
    mid = client.post("/api/meetings", data={"transcript_text": "你好"}).json()["id"]
    _wait(client, mid)
    assert client.patch(f"/api/meetings/{mid}", json={"template": "nope"}).status_code == 422
    assert client.patch(f"/api/meetings/{mid}", json={"template": ""}).status_code == 422
    assert client.patch(f"/api/meetings/{mid}", json={"template": None}).status_code == 422
    hooks.register_template("project", "專題討論", "", "依議題整理")
    assert client.patch(f"/api/meetings/{mid}", json={"template": "project"}).status_code == 200
    assert client.get(f"/api/meetings/{mid}").json()["template"] == "project"
    # 只改標題不會動到 template
    assert client.patch(f"/api/meetings/{mid}", json={"title": "新標題"}).status_code == 200
    assert client.get(f"/api/meetings/{mid}").json()["template"] == "project"


def test_template_reaches_prompt_rule(client, monkeypatch):
    """設定的 template 會經由基線 prompt_rule 進到提示詞（K2 add_prompt_rule）。"""
    hooks.register_template("interview", "訪談", "", "重點依受訪者觀點整理")
    seen = {}

    def fake_summarize(text, participants=None, rules=None):
        seen["rules"] = rules
        return good_output()
    monkeypatch.setattr(llm, "summarize", fake_summarize)
    mid = client.post("/api/meetings", data={"transcript_text": "你好", "template": "interview"}).json()["id"]
    assert _wait(client, mid)["status"] == "done"
    assert seen["rules"] and "重點依受訪者觀點整理" in seen["rules"]
