"""端到端（本機）：HTTP 上傳音檔 → ffmpeg 切段 → gemini-transcribe-1 轉寫 → gemini-4-hydrogen 摘要 → done。

STT 與 LLM 都不 mock：用真實的 google-genai SDK 打 tests/fake_gemini_server.py（只認 /v1beta/）。
這驗證專案與 SDK 的整合（路徑、請求格式、回應解析），**不代表**真實 Google 服務一定通過；
真實 API 請用 `python scripts/check_gemini.py <音檔>` 驗證。
"""
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("google.genai")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import fake_llm, gemini  # noqa: E402
from helpers import make_wav  # noqa: E402
from tests.fake_gemini_server import FakeGemini  # noqa: E402


@pytest.fixture
def env(tmp_path, monkeypatch):
    srv = FakeGemini(fake_llm.summary_output().model_dump_json())
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "FAKE_LLM", False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_BASE_URL", srv.url)
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setattr(config, "GEMINI_STT_MODEL", "gemini-transcribe-1")
    monkeypatch.setattr(config, "GEMINI_THINKING_LEVEL", "")
    monkeypatch.setattr(config, "OPENCC_CONFIG", "off")
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    db.init_db()
    yield TestClient(app), srv
    srv.close()


def _wait(client, mid):
    m = {}
    for _ in range(150):
        m = client.get(f"/api/meetings/{mid}").json()
        if m["status"] in ("done", "failed", "transcribed"):
            return m
        time.sleep(0.1)
    return m


def test_audio_to_summary_runs_end_to_end_on_v1beta(env, tmp_path):
    client, srv = env
    wav = tmp_path / "s.wav"
    make_wav(wav, 2)
    r = client.post("/api/meetings", files={"file": ("週會.wav", wav.read_bytes(), "audio/wav")})
    assert r.status_code == 201, r.text
    m = _wait(client, r.json()["id"])
    assert m["status"] == "done", m.get("error_message") or m
    assert m["transcript_complete"] is True
    assert [s["text"] for s in m["transcript"]] == ["大家好。", "開始開會吧"]
    assert m["summary"] and m["summary"]["overview"]
    assert m["has_timestamps"] is True
    paths = srv.paths()
    assert "POST /v1beta/interactions" in paths
    assert any(p.endswith(":generateContent") and "gemini-4-hydrogen" in p for p in paths)
    assert not [p for p in paths if "/v1/" in p], paths
