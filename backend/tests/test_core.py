"""不需要 fastapi / faster-whisper / Gemini 即可執行的核心邏輯測試。"""
import subprocess

import pytest

from app import config, db
from app.schemas import LLMOutput
from app.services import audio, export, llm, pipeline, stt


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    return tmp_path


def make_wav(path, seconds=2):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={seconds}", str(path)], check=True)


def new_meeting(env, name="a.wav", make=True):
    p = config.audio_dir() / name
    if make:
        make_wav(p)
    else:
        p.write_bytes(b"not audio")
    db.create_meeting(id="m1", title="測試", meeting_date="2026-11-12",
                      participants=[], audio_path=str(p), duration_sec=2)
    return "m1"


GOOD = LLMOutput.model_validate({
    "overview": "摘要", "key_points": ["a", "b", "c"],
    "action_items": [{"owner": " ", "task": "做事", "due": "", "source_sec": 5}],
    "decisions": [{"content": "決定", "source_sec": 7}],
})


def test_normalize_segments_monotonic_and_clean():
    conv = lambda t: t.replace("软", "軟")
    raw = [(0, 3, " 软体 "), (2.5, 4, "   "), (2.0, 5, "後段"), (6, 5.5, "倒退")]
    out = stt.normalize_segments(raw, convert=conv)
    assert [s["text"] for s in out] == ["軟体", "後段", "倒退"]
    prev = 0
    for s in out:
        assert s["start"] >= prev and s["end"] >= s["start"]
        prev = s["end"]


def test_llm_schema_defaults():
    a = GOOD.action_items[0]
    assert a.owner == "未指定" and a.due is None


def test_llm_schema_rejects_bad_key_points():
    with pytest.raises(Exception):
        LLMOutput.model_validate({"overview": "x", "key_points": ["a"], "action_items": [], "decisions": []})


def test_probe_duration_and_non_audio(env):
    p = env / "x.wav"
    make_wav(p, 2)
    assert 1.9 < audio.probe_duration(p) < 2.2
    bad = env / "x.txt"
    bad.write_text("hello")
    with pytest.raises(audio.NotAudioError):
        audio.probe_duration(bad)


def test_probe_webm_without_duration(env):
    src, dst = env / "s.wav", env / "r.webm"
    make_wav(src, 3)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c:a", "libopus",
                    "-fflags", "+bitexact", "-flags:a", "+bitexact", str(dst)], check=True)
    assert 2.5 < audio.probe_duration(dst) < 3.5


def test_pipeline_happy_path(env, monkeypatch):
    mid = new_meeting(env)
    monkeypatch.setattr(stt, "transcribe", lambda wav: [
        {"start": 0, "end": 1, "text": "第一句"}, {"start": 1, "end": 2, "text": "第二句"}])
    monkeypatch.setattr(llm, "summarize", lambda text: GOOD)
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert m["status"] == "done"
    r = db.get_result(mid)
    assert len(r["transcript"]) == 2 and r["summary"]["overview"] == "摘要"
    assert r["action_items"][0]["owner"] == "未指定" and r["action_items"][0]["due"] is None
    assert not list(config.tmp_dir().glob("*.wav"))  # 暫存 wav 已刪除
    assert (config.audio_dir() / "a.wav").exists()   # 原始音檔保留


def test_summary_failure_then_retry_keeps_transcript(env, monkeypatch):
    mid = new_meeting(env)
    calls = {"stt": 0}

    def fake_stt(wav):
        calls["stt"] += 1
        return [{"start": 0, "end": 1, "text": "字"}]

    def boom(text):
        raise llm.LLMError("未設定 GEMINI_API_KEY")

    monkeypatch.setattr(stt, "transcribe", fake_stt)
    monkeypatch.setattr(llm, "summarize", boom)
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["failed_stage"]) == ("failed", "summarizing")
    assert "GEMINI_API_KEY" in m["error_message"]

    monkeypatch.setattr(llm, "summarize", lambda text: GOOD)
    pipeline.prepare_retry(m)
    assert db.get_meeting(mid)["status"] == "queued"
    pipeline.run_meeting(mid)
    assert db.get_meeting(mid)["status"] == "done"
    assert calls["stt"] == 1  # 已有逐字稿，不重新轉寫


def test_corrupt_audio_fails_in_transcribing_and_retry(env, monkeypatch):
    mid = new_meeting(env, name="bad.wav", make=False)
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["failed_stage"]) == ("failed", "transcribing")
    # 修正（換成好檔案）後重試
    make_wav(config.audio_dir() / "bad.wav")
    monkeypatch.setattr(stt, "transcribe", lambda wav: [{"start": 0, "end": 1, "text": "字"}])
    monkeypatch.setattr(llm, "summarize", lambda text: GOOD)
    pipeline.prepare_retry(m)
    pipeline.run_meeting(mid)
    assert db.get_meeting(mid)["status"] == "done"


def test_no_speech(env, monkeypatch):
    mid = new_meeting(env)
    monkeypatch.setattr(stt, "transcribe", lambda wav: [])
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert m["status"] == "failed" and m["error_message"] == "未偵測到可辨識的語音"


def test_duration_over_limit_in_pipeline(env, monkeypatch):
    mid = new_meeting(env)
    monkeypatch.setattr(config, "MAX_DURATION_MIN", 0)
    pipeline.run_meeting(mid)
    assert db.get_meeting(mid)["status"] == "failed"


def test_repair_interrupted(env):
    new_meeting(env)
    assert db.repair_interrupted() == 1
    m = db.get_meeting("m1")
    assert m["status"] == "failed" and m["failed_stage"] == "transcribing"


def test_second_meeting_stays_queued_until_lock_released(env, monkeypatch):
    import threading, time
    mid = new_meeting(env)
    monkeypatch.setattr(stt, "transcribe", lambda wav: [{"start": 0, "end": 1, "text": "字"}])
    monkeypatch.setattr(llm, "summarize", lambda text: GOOD)
    stt.TRANSCRIBE_LOCK.acquire()
    t = threading.Thread(target=pipeline.run_meeting, args=(mid,))
    t.start()
    time.sleep(0.5)
    assert db.get_meeting(mid)["status"] == "queued"
    stt.TRANSCRIBE_LOCK.release()
    t.join(10)
    assert db.get_meeting(mid)["status"] == "done"


def test_export_markdown(env):
    mid = new_meeting(env)
    db.replace_segments(mid, [{"start": 0, "end": 1, "text": "你好"}, {"start": 65, "end": 66, "text": "再見"}])
    db.save_summary(mid, "總結", ["a", "b", "c"],
                    [{"owner": "小明", "task": "a|b\nc", "due": None, "source_sec": 65}], [])
    m = db.get_meeting(mid)
    md = export.build_markdown(m, db.get_result(mid))
    assert md.startswith("# 測試\n- 日期：2026-11-12\n- 參與者：未填")
    assert "| 小明 | a\\|b c | - | 01:05 |" in md
    assert "## 決議事項\n本次未擷取到" in md
    assert "[01:05] 再見" in md
    assert export.export_filename({"title": 'a/b:c "d"', "meeting_date": "2026-11-12"}) == "2026-11-12_a_b_c_d.md"
