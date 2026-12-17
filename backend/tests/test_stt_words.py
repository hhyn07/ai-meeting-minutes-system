"""stt_words（gemini-transcribe-1 回應解析）、模型名稱正規化、重試分類與錯誤日誌。純函式，不呼叫 API。"""
import logging
from types import SimpleNamespace as NS

import pytest

from app import config
from app.services import gemini, stt_words as w


# ---------- 模型名稱 ----------

@pytest.mark.parametrize("raw,expected", [
    ("gemini-4-hydrogen", "gemini-4-hydrogen"),
    ("Gemini 4 Hydrogen", "gemini-4-hydrogen"),
    ("Hydrogen", "gemini-4-hydrogen"),
    ("Gemini Transcribe 1", "gemini-transcribe-1"),
    ("Transcribe 1", "gemini-transcribe-1"),
    ("models/gemini-transcribe-1", "gemini-transcribe-1"),
    ("", ""),
    (None, ""),
])
def test_normalize_model_id(raw, expected):
    assert config.normalize_model_id(raw) == expected


def test_model_kind():
    assert config.is_transcribe_model("gemini-transcribe-1")
    assert not config.is_transcribe_model("gemini-transcribe-live-1")
    assert config.is_live_transcribe_model("gemini-transcribe-live-1")
    assert not config.is_transcribe_model("gemini-4-hydrogen")


# ---------- 時間偏移 ----------

@pytest.mark.parametrize("v,expected", [
    ("0.100s", 0.1), ("12", 12.0), (1.5, 1.5), ({"seconds": 2, "nanos": 500_000_000}, 2.5),
    (None, None), ("abc", None), ("-1s", None), (True, None),
])
def test_parse_offset(v, expected):
    assert w.parse_offset(v) == expected


# ---------- 擷取逐字標註（dict 與 SDK 物件兩種形式） ----------

def _ann(text, s, e):
    return {"type": "word_info", "text": text, "start_offset": s, "end_offset": e}


def test_extract_words_dict_and_object_forms():
    as_dict = {"steps": [{"content": [{"annotations": [_ann("你好", "0.1s", "0.5s"), {"type": "other"}]}]}]}
    as_obj = NS(steps=[NS(content=[NS(annotations=[NS(type="word_info", text="你好", start_offset="0.1s", end_offset="0.5s")])])])
    for it in (as_dict, as_obj):
        assert w.extract_words(it) == [{"text": "你好", "start": 0.1, "end": 0.5}]
    assert w.extract_words(NS()) == [] and w.extract_words({}) == []


# ---------- 切句 ----------

def test_group_words_splits_on_sentence_end_and_gap_and_keeps_start():
    words = [
        {"text": "大家", "start": 0.0, "end": 0.4}, {"text": "好。", "start": 0.4, "end": 0.8},
        {"text": "今天", "start": 1.0, "end": 1.4}, {"text": "開會", "start": 1.4, "end": 1.8},
        {"text": "討論", "start": 5.0, "end": 5.4},          # 停頓 3.2 秒 → 另起一句
    ]
    assert w.group_words(words) == [(0.0, "大家好。"), (1.0, "今天開會"), (5.0, "討論")]


def test_group_words_spaces_only_between_ascii_words():
    words = [{"text": t, "start": i * 0.3, "end": i * 0.3 + 0.2} for i, t in enumerate(["我們", "用", "Docker", "and", "Redis", "部署"])]
    assert w.group_words(words)[0][1] == "我們用Docker and Redis部署"


def test_group_words_respects_max_chars():
    words = [{"text": "字" * 10, "start": float(i), "end": i + 0.9} for i in range(10)]
    segs = w.group_words(words, max_chars=30, max_gap=99)
    assert len(segs) >= 3 and all(len(t) <= 40 for _, t in segs)


def test_group_words_handles_missing_times():
    segs = w.group_words([{"text": "你好。", "start": None, "end": None}, {"text": "再見", "start": None, "end": None}])
    assert segs == [(None, "你好。"), (None, "再見")]


def test_split_sentences_fallback():
    assert w.split_sentences("第一句。第二句！\n第三句") == ["第一句。", "第二句！", "第三句"]
    assert w.split_sentences("") == []


# ---------- 重試分類與錯誤日誌 ----------

class ApiErr(Exception):
    def __init__(self, code, message="boom"):
        super().__init__(message)
        self.code, self.message = code, message


@pytest.mark.parametrize("exc", [TypeError("x"), AttributeError("x"), ImportError("x"), ValueError("x")])
def test_programming_errors_are_not_transient(exc):
    assert gemini.is_transient(exc) is False


def test_sdk_mismatch_fails_fast_with_actionable_message(monkeypatch):
    sleeps = []
    monkeypatch.setattr(gemini.time, "sleep", sleeps.append)

    def fn():
        raise TypeError("unexpected keyword argument 'thinking_level'")

    with pytest.raises(gemini.GeminiError) as e:
        gemini.call_with_backoff(fn, backoffs=gemini.STT_BACKOFF)
    assert sleeps == [] and "google-genai" in str(e.value)


def test_final_failure_is_logged_to_terminal_with_status_and_server_message(monkeypatch, caplog):
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    with caplog.at_level(logging.WARNING, logger=gemini.log.name):
        with pytest.raises(gemini.GeminiError):
            gemini.call_with_backoff(lambda: (_ for _ in ()).throw(ApiErr(404, "models/xyz is not found")), label="STT xyz")
    text = caplog.text
    assert "STT xyz" in text and "HTTP=404" in text and "models/xyz is not found" in text


def test_transient_retry_is_logged(monkeypatch, caplog):
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    n = {"c": 0}

    def fn():
        n["c"] += 1
        if n["c"] == 1:
            raise ApiErr(503, "overloaded")
        return "ok"

    with caplog.at_level(logging.WARNING, logger=gemini.log.name):
        assert gemini.call_with_backoff(fn) == "ok"
    assert "503" in caplog.text and "overloaded" in caplog.text


def test_generation_kwargs_empty_by_default(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_TEMPERATURE", None)
    monkeypatch.setattr(config, "GEMINI_THINKING_LEVEL", "")
    assert gemini.generation_kwargs() == {}
