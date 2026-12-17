"""回歸測試：Gemini API 版本（2026-12-14 的 404 事件）。

事件：requirements 為 google-genai>=2.34.0（無上限），重建環境後裝到 3.x；3.x 的預設 API 版本是 v1
（2.x 是 v1beta），於是 Interactions／Files／generateContent 全部打到 /v1/...，而 gemini-transcribe-1
官方文件要求 v1beta，Google Dashboard 出現 404。
這裡用真實的 google-genai SDK 打本機假伺服器（tests/fake_gemini_server.py，只認 /v1beta/），
驗證專案實際送出的路徑；全部在本機，不連外、不需金鑰。
"""
import json
from pathlib import Path

import pytest

from app import config
from app.services import fake_llm, gemini, llm, stt

pytest.importorskip("google.genai")
from tests.fake_gemini_server import FakeGemini  # noqa: E402


@pytest.fixture
def fake(monkeypatch, tmp_path):
    summary = fake_llm.summary_output().model_dump_json()
    srv = FakeGemini(summary)
    monkeypatch.setattr(config, "FAKE_LLM", False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_BASE_URL", srv.url)
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setattr(config, "GEMINI_STT_MODEL", "gemini-transcribe-1")
    monkeypatch.setattr(config, "GEMINI_THINKING_LEVEL", "")
    monkeypatch.setattr(config, "OPENCC_CONFIG", "off")
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    yield srv
    srv.close()


@pytest.fixture
def mp3(tmp_path) -> Path:
    p = tmp_path / "chunk.mp3"
    p.write_bytes(b"ID3" + b"\x00" * 64)
    return p


def test_default_api_version_is_v1beta():
    assert config.GEMINI_API_VERSION == "v1beta"


def test_client_always_sets_api_version_explicitly(fake):
    c = gemini.make_client()
    assert c._api_client._http_options.api_version == "v1beta"


def test_transcribe1_full_path_uses_only_v1beta(fake, mp3):
    segs = stt.transcribe_chunk(mp3, offset=600.0, duration=30.0)
    assert [s["text"] for s in segs] == ["大家好。", "開始開會吧"]
    assert segs[0]["start"] == pytest.approx(600.1) and segs[1]["start"] == pytest.approx(602.0)
    paths = fake.paths()
    assert any(p == "POST /upload/v1beta/files" for p in paths), paths
    assert "POST /v1beta/interactions" in paths, paths
    assert "DELETE /v1beta/files/abc" in paths, paths      # 轉完會刪掉上傳的音檔
    assert not [p for p in paths if "/v1/" in p], paths
    body = next(r["body"] for r in fake.requests if r["path"] == "/v1beta/interactions")
    assert body["model"] == "gemini-transcribe-1"
    first = body["input"][0]
    audio = first["content"][0] if first.get("type") == "user_input" else first   # SDK 3.x 會自動包成 user_input 步驟
    assert audio["type"] == "audio" and audio["mime_type"] == "audio/mpeg" and audio["uri"].endswith("/v1beta/files/abc")
    assert body["generation_config"]["transcription_config"]["mode"] == {
        "type": "verbatim", "timestamp_granularities": ["word"]}


def test_hydrogen_summary_uses_v1beta(fake):
    out = llm.summarize("[#0] 大家好。")
    assert out.overview
    assert fake.paths() == ["POST /v1beta/models/gemini-4-hydrogen:generateContent"]


def test_wrong_version_reproduces_the_404_and_message_names_the_version(fake, mp3, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_VERSION", "v1")      # 重現事故設定
    with pytest.raises(gemini.GeminiError) as ei:
        stt.transcribe_chunk(mp3, 0.0, 30.0)
    msg = str(ei.value)
    assert "404" in msg and "GEMINI_API_VERSION=v1" in msg and "v1beta" in msg
    # 失敗點因 SDK 版本而異：3.x 在檔案上傳（/upload/v1/files）就 404；2.x 上傳走 v1beta、到 /v1/interactions 才 404
    assert {"POST /upload/v1/files", "POST /v1/interactions"} & set(fake.paths()), fake.paths()


def test_api_version_env_override(monkeypatch):
    import importlib
    monkeypatch.setenv("GEMINI_API_VERSION", "v1alpha")
    try:
        assert importlib.reload(config).GEMINI_API_VERSION == "v1alpha"
    finally:
        monkeypatch.delenv("GEMINI_API_VERSION")
        importlib.reload(config)


def test_requirements_pins_sdk_major():
    req = (Path(__file__).resolve().parents[1] / "requirements.txt").read_text()
    line = next(l for l in req.splitlines() if l.startswith("google-genai"))
    assert "<" in line, "google-genai 必須有上限，避免大版本升級悄悄改變預設行為"
