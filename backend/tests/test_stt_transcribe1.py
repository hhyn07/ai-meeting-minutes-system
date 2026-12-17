"""stt.transcribe_chunk 的 gemini-transcribe-1 路徑（Interactions API）：全部 mock，不呼叫 API。"""
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from app import config
from app.services import gemini, stt


def _interaction(words=None, text="", status="completed"):
    ann = [{"type": "word_info", "text": t, "start_offset": f"{s}s", "end_offset": f"{e}s"} for t, s, e in (words or [])]
    return NS(status=status, output_text=text, steps=[NS(content=[NS(annotations=ann)])] if ann else [])


@pytest.fixture(autouse=True)
def _real_path(monkeypatch):
    monkeypatch.setattr(config, "FAKE_LLM", False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_STT_MODEL", "gemini-transcribe-1")
    monkeypatch.setattr(config, "OPENCC_CONFIG", "off")
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)


def test_word_timestamps_become_segments_with_chunk_offset(monkeypatch):
    it = _interaction([("大家", 0.0, 0.4), ("好。", 0.4, 0.8), ("開始", 2.0, 2.4), ("吧", 2.4, 2.6)])
    monkeypatch.setattr(stt, "_call_transcribe", lambda path: it)
    segs = stt.transcribe_chunk(Path("x.mp3"), offset=600.0, duration=30.0)
    assert [s["text"] for s in segs] == ["大家好。", "開始吧"]
    assert segs[0]["start"] == 600.0 and segs[1]["start"] == 602.0


def test_plain_text_fallback_spreads_times_over_chunk(monkeypatch):
    monkeypatch.setattr(stt, "_call_transcribe", lambda path: _interaction(text="第一句。第二句。"))
    segs = stt.transcribe_chunk(Path("x.mp3"), offset=0.0, duration=10.0)
    assert [s["text"] for s in segs] == ["第一句。", "第二句。"]
    assert segs[0]["start"] == 0.0 and 0.0 < segs[1]["start"] < 10.0


def test_empty_result_returns_no_segments(monkeypatch):
    monkeypatch.setattr(stt, "_call_transcribe", lambda path: _interaction())
    assert stt.transcribe_chunk(Path("x.mp3"), 0.0, 10.0) == []


def test_incomplete_status_is_reported(monkeypatch):
    monkeypatch.setattr(stt, "_call_transcribe", lambda path: _interaction(text="x", status="failed"))
    with pytest.raises(gemini.GeminiError, match="未完成"):
        stt.transcribe_chunk(Path("x.mp3"), 0.0, 10.0)


def test_live_model_is_rejected_with_clear_message(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_STT_MODEL", "gemini-transcribe-live-1")
    with pytest.raises(gemini.GeminiError, match="即時串流"):
        stt.transcribe_chunk(Path("x.mp3"), 0.0, 10.0)


def test_old_sdk_without_interactions_gives_actionable_error(monkeypatch):
    monkeypatch.setattr(gemini, "make_client", lambda *a, **k: NS(files=NS()))   # 沒有 interactions 屬性
    with pytest.raises(gemini.GeminiError, match="google-genai"):
        stt.transcribe_chunk(Path("x.mp3"), 0.0, 10.0)


def test_non_transcribe_model_still_uses_json_path(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_STT_MODEL", "gemini-4-hydrogen")
    called = {}
    monkeypatch.setattr(stt, "_call_transcribe", lambda p: called.setdefault("interactions", True))
    monkeypatch.setattr(stt, "_call_gemini", lambda data, hint: '{"segments":[{"start":"00:01","text":"你好"}]}')
    monkeypatch.setattr(Path, "read_bytes", lambda self: b"x")
    segs = stt.transcribe_chunk(Path("x.mp3"), 0.0, 10.0)
    assert segs[0]["text"] == "你好" and "interactions" not in called
