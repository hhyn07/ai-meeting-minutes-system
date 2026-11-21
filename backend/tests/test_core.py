"""核心邏輯測試：資料庫與遷移、Gemini 轉寫整理、管線、匯出。全部 mock，不呼叫 Gemini。"""
import logging
import sqlite3
import threading
import time

import pytest

from app import config, db
from app.schemas import LLMOutput, STTSegment
from app.services import audio, export, gemini, llm, maintenance, pipeline, stt

from helpers import good_output, make_wav, new_meeting


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "OPENCC_CONFIG", "off")
    db.init_db()
    return tmp_path


def seg(start, text, speaker=None):
    return {"start": start, "end": start + 1, "text": text, "speaker": speaker}


def fake_chunks(monkeypatch, n=3, dur=10.0):
    """不實際切音檔：直接回傳 n 段。"""
    def fake(src, out_dir, chunk_sec, bitrate_kbps=48):
        out_dir.mkdir(parents=True, exist_ok=True)
        return [audio.Chunk(out_dir / f"c{i}.mp3", i * dur, dur) for i in range(n)]
    monkeypatch.setattr(audio, "encode_chunks", fake)
    monkeypatch.setattr(audio, "probe_duration", lambda p: n * dur)


# ---------- 轉寫結果整理 ----------

def test_normalize_segments_monotonic_and_clean():
    conv = lambda t: t.replace("软", "軟")
    raw = [(0, 3, " 软体 "), (2.5, 4, "   "), (2.0, 5, "後段"), (6, 5.5, "倒退")]
    out = stt.normalize_segments(raw, convert=conv)
    assert [s["text"] for s in out] == ["軟体", "後段", "倒退"]
    prev = 0
    for s in out:
        assert s["start"] >= prev and s["end"] >= s["start"]
        prev = s["end"]


@pytest.mark.parametrize("raw,expected", [
    ("01:05", 65.0), ("[01:05]", 65.0), ("1:02:03", 3723.0), ("75:03", 4503.0),
    ("00:01.5", 1.5), ("12", 12.0), ("abc", None), ("", None),
])
def test_parse_timestamp(raw, expected):
    assert stt.parse_timestamp(raw) == expected


def test_build_segments_offset_clamp_and_empty():
    items = [STTSegment(start="00:00", text="第一句"), STTSegment(start="00:05", text="  "),
             STTSegment(start="00:08", text="第二句"), STTSegment(start="99:00", text="超出")]
    out = stt.build_segments(items, offset=600, duration=20, convert=lambda t: t)
    assert [s["text"] for s in out] == ["第一句", "第二句", "超出"]
    assert out[0]["start"] == 600 and out[1]["start"] == 608
    assert out[2]["start"] == 620            # 超出長度 → 夾在這段結尾
    assert all(a["end"] <= b["start"] + 1e-6 for a, b in zip(out, out[1:]))


def test_build_segments_spreads_when_timestamps_unusable():
    items = [STTSegment(start="", text="甲" * 10), STTSegment(start="", text="乙" * 30)]
    out = stt.build_segments(items, offset=0, duration=40, convert=lambda t: t)
    assert out[0]["start"] == 0 and out[1]["start"] == pytest.approx(10)


# ---------- Schema 與來源 ----------

def test_llm_schema_defaults_and_bounds():
    out = good_output()
    a = out.action_items[0]
    assert a.owner == "未指定" and a.due is None
    with pytest.raises(Exception):
        good_output(key_points=[])
    with pytest.raises(Exception):
        good_output(key_points=[str(i) for i in range(8)])
    assert [k.text for k in good_output(key_points=["只有一點"]).key_points] == ["只有一點"]   # H-2（M02 起重點是 {text, source_idx} 物件）


def test_source_idx_garbage_becomes_none():
    out = good_output(action_items=[{"owner": "x", "task": "t", "source_idx": "abc"},
                                    {"owner": "x", "task": "t", "source_idx": -3}])
    assert [a.source_idx for a in out.action_items] == [None, None]


def test_resolve_sources_backfills_seconds_and_flags_unknown_idx():
    segs = [{"idx": 0, "start_sec": 0.0}, {"idx": 1, "start_sec": 12.5}]
    out = good_output(action_items=[{"owner": "a", "task": "t1", "source_idx": 1},
                                    {"owner": "a", "task": "t2", "source_idx": 99}],
                      decisions=[{"content": "d", "source_idx": None}])
    actions, decisions = llm.resolve_sources(out, segs, has_timestamps=True)
    assert (actions[0]["source_idx"], actions[0]["source_sec"]) == (1, 12.5)
    assert (actions[1]["source_idx"], actions[1]["source_sec"]) == (None, None)
    assert decisions[0]["source_sec"] is None
    a2, _ = llm.resolve_sources(out, segs, has_timestamps=False)
    assert a2[0]["source_sec"] == 0.0


def test_build_transcript_text_formats():
    rows = [{"idx": 0, "start_sec": 65, "speaker": "小明", "text": "你好"}]
    assert llm.build_transcript_text(rows) == "[#0 01:05] 小明：你好"
    assert llm.build_transcript_text(rows, has_timestamps=False) == "[#0] 小明：你好"


# ---------- Gemini 錯誤分類（H-5）與衛生（H-7） ----------

class FakeApiError(Exception):
    def __init__(self, code, message="boom"):
        super().__init__(message)
        self.code = code
        self.message = message


def test_auth_error_not_retried_and_message_is_clear(monkeypatch):
    calls = []
    monkeypatch.setattr(gemini.time, "sleep", lambda s: calls.append(("sleep", s)))

    def fn():
        calls.append("call")
        raise FakeApiError(401, "API key not valid")

    with pytest.raises(gemini.GeminiError) as e:
        gemini.call_with_backoff(fn)
    assert calls == ["call"] and "金鑰" in str(e.value)


@pytest.mark.parametrize("code", [400, 403, 404])
def test_other_client_errors_not_retried(monkeypatch, code):
    n = {"c": 0}
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)

    def fn():
        n["c"] += 1
        raise FakeApiError(code)

    with pytest.raises(gemini.GeminiError):
        gemini.call_with_backoff(fn)
    assert n["c"] == 1


def test_transient_errors_retry_with_backoff(monkeypatch):
    sleeps, n = [], {"c": 0}
    monkeypatch.setattr(gemini.time, "sleep", sleeps.append)

    def fn():
        n["c"] += 1
        if n["c"] < 3:
            raise FakeApiError(429 if n["c"] == 1 else 503)
        return "ok"

    assert gemini.call_with_backoff(fn, backoffs=(2.0, 5.0)) == "ok"
    assert sleeps == [2.0, 5.0]
    n["c"] = -10  # 永遠失敗：重試用盡後丟 GeminiError
    with pytest.raises(gemini.GeminiError):
        gemini.call_with_backoff(fn, backoffs=(1.0,))


def test_connection_error_without_status_is_transient():
    assert gemini.is_transient(ConnectionError("x")) is True
    assert gemini.is_transient(FakeApiError(500)) is True
    assert gemini.is_transient(FakeApiError(401)) is False


def test_validation_failure_does_not_leak_transcript(env, monkeypatch, caplog):
    secret = "機密內容XYZ"
    monkeypatch.setattr(llm, "_call_gemini", lambda prompt: '{"overview": 123}')
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(gemini.GeminiError) as e:
            llm.summarize(f"[#0] {secret}")
    assert secret not in str(e.value) and secret not in caplog.text


def test_missing_key_message(env, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    with pytest.raises(gemini.GeminiError, match="GEMINI_API_KEY"):
        llm.summarize("x")


def test_response_text_detects_truncation():
    class C:
        finish_reason = "FinishReason.MAX_TOKENS"

    class R:
        text = "{}"
        candidates = [C()]

    with pytest.raises(gemini.GeminiError, match="截斷"):
        gemini.response_text(R())


# ---------- 音檔 ----------

def test_probe_duration_and_non_audio(env):
    p = env / "x.wav"
    make_wav(p, 2)
    assert 1.9 < audio.probe_duration(p) < 2.2
    bad = env / "x.txt"
    bad.write_text("hello")
    with pytest.raises(audio.NotAudioError):
        audio.probe_duration(bad)


def test_encode_chunks_splits_with_cumulative_offsets(env):
    src = env / "long.wav"
    make_wav(src, 25)
    chunks = audio.encode_chunks(src, env / "work", chunk_sec=10)
    assert len(chunks) == 3
    assert chunks[0].offset == 0
    assert chunks[1].offset == pytest.approx(chunks[0].duration)
    assert sum(c.duration for c in chunks) == pytest.approx(25, abs=0.5)
    assert all(c.path.suffix == ".mp3" and c.path.stat().st_size > 0 for c in chunks)


# ---------- 管線：逐字稿優先 ----------

def test_transcript_visible_before_summary_and_chunks_stream_in(env, monkeypatch):
    mid = new_meeting()
    fake_chunks(monkeypatch, n=3)
    seen_during_stt = []

    def fake_stt(path, offset, duration, hint=""):
        seen_during_stt.append((db.count_segments(mid), db.get_meeting(mid)["status"]))
        return [seg(offset, f"段{path.stem}")]

    def fake_sum(text, participants=None, **kw):
        m = db.get_meeting(mid)
        # 摘要開始時，逐字稿已完整寫入且可被讀取，狀態是 summarizing
        assert m["status"] == "summarizing" and m["transcript_complete"] is True
        assert len(db.get_segments(mid)) == 3
        return good_output()

    monkeypatch.setattr(stt, "transcribe_chunk", fake_stt)
    monkeypatch.setattr(llm, "summarize", fake_sum)
    pipeline.run_meeting(mid)

    assert seen_during_stt == [(0, "transcribing"), (1, "transcribing"), (2, "transcribing")]  # 逐段累積
    m = db.get_meeting(mid)
    assert m["status"] == "done" and (m["chunks_done"], m["chunks_total"]) == (3, 3)
    r = db.get_result(mid)
    assert [s["idx"] for s in r["transcript"]] == [0, 1, 2]
    assert r["action_items"][0]["source_sec"] == r["transcript"][1]["start_sec"]
    assert r["action_items"][0]["owner"] == "未指定"
    assert not list(config.tmp_dir().iterdir())          # 暫存分段已刪除
    assert (config.audio_dir() / "a.wav").exists()        # 原始音檔保留


def test_chunk_failure_keeps_partial_transcript_and_retry_resumes(env, monkeypatch):
    mid = new_meeting()
    fake_chunks(monkeypatch, n=3)
    calls = []
    state = {"fail": True}

    def fake_stt(path, offset, duration, hint=""):
        calls.append(path.stem)
        if path.stem == "c1" and state["fail"]:
            raise gemini.GeminiError("Gemini 額度或速率已達上限（HTTP 429）")
        return [seg(offset, path.stem)]

    monkeypatch.setattr(stt, "transcribe_chunk", fake_stt)
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output())
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["failed_stage"]) == ("failed", "transcribing")
    assert "429" in m["error_message"]
    assert [s["text"] for s in db.get_segments(mid)] == ["c0"]     # 已完成的部分仍可看、可下載
    assert m["transcript_complete"] is False

    state["fail"] = False
    calls.clear()
    pipeline.prepare_retry(m)
    assert [s["text"] for s in db.get_segments(mid)] == ["c0"]     # 重試不清掉逐字稿
    pipeline.run_meeting(mid)
    assert calls == ["c1", "c2"]                                   # 從中斷處接續，不重轉 c0
    assert db.get_meeting(mid)["status"] == "done"
    assert [s["text"] for s in db.get_segments(mid)] == ["c0", "c1", "c2"]


def test_summary_failure_keeps_transcript_and_retry_skips_stt(env, monkeypatch):
    mid = new_meeting()
    fake_chunks(monkeypatch, n=1)
    n = {"stt": 0}

    def fake_stt(path, offset, duration, hint=""):
        n["stt"] += 1
        return [seg(0, "字")]

    def boom(text, participants=None, **kw):
        raise gemini.GeminiError("Gemini 金鑰無效或沒有權限（HTTP 401）")

    monkeypatch.setattr(stt, "transcribe_chunk", fake_stt)
    monkeypatch.setattr(llm, "summarize", boom)
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["failed_stage"]) == ("failed", "summarizing")
    assert m["transcript_complete"] is True and len(db.get_segments(mid)) == 1

    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output())
    pipeline.prepare_retry(m)
    pipeline.run_meeting(mid)
    assert db.get_meeting(mid)["status"] == "done" and n["stt"] == 1


def test_transcript_only_then_summarize_later(env, monkeypatch):
    mid = new_meeting(want_summary=False)
    fake_chunks(monkeypatch, n=1)
    monkeypatch.setattr(stt, "transcribe_chunk", lambda p, o, d, h="": [seg(0, "字")])
    called = []
    monkeypatch.setattr(llm, "summarize", lambda t, participants=None, **kw: called.append(1) or good_output())
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert m["status"] == "transcribed" and m["transcript_complete"] and not called
    db.request_summary(mid)
    assert db.get_meeting(mid)["status"] == "summarizing"
    pipeline.run_meeting(mid)
    assert db.get_meeting(mid)["status"] == "done" and called == [1]


def test_missing_key_fails_before_any_transcription(env, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    mid = new_meeting()
    monkeypatch.setattr(stt, "transcribe_chunk", lambda *a, **k: pytest.fail("不應呼叫轉寫"))
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert (m["status"], m["failed_stage"]) == ("failed", "transcribing")
    assert "GEMINI_API_KEY" in m["error_message"]


def test_transcript_input_skips_stt_and_needs_no_audio(env, monkeypatch):
    monkeypatch.setattr(stt, "transcribe_chunk", lambda *a, **k: pytest.fail("不應呼叫轉寫"))
    monkeypatch.setattr(llm, "summarize", lambda t, participants=None, **kw: good_output())
    db.create_meeting(id="t1", title="貼上", meeting_date="2026-11-12", participants=[],
                      audio_path="", duration_sec=None, input_type="transcript",
                      has_timestamps=False, segments=[seg(0, "一"), seg(0, "二")])
    pipeline.run_meeting("t1")
    m = db.get_meeting("t1")
    assert m["status"] == "done" and m["has_timestamps"] is False


def test_keep_audio_false_deleted_on_success_kept_on_failure(env, monkeypatch):
    fake_chunks(monkeypatch, n=1)
    monkeypatch.setattr(stt, "transcribe_chunk", lambda p, o, d, h="": [seg(0, "字")])
    mid = new_meeting("k1", "k1.wav", keep_audio=False)
    monkeypatch.setattr(llm, "summarize", lambda t, participants=None, **kw: good_output())
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert m["status"] == "done" and m["audio_path"] == "" and m["audio_deleted_at"]
    assert not (config.audio_dir() / "k1.wav").exists()

    mid2 = new_meeting("k2", "k2.wav", keep_audio=False)
    monkeypatch.setattr(llm, "summarize", lambda t, participants=None, **kw: (_ for _ in ()).throw(gemini.GeminiError("x")))
    pipeline.run_meeting(mid2)
    assert db.get_meeting(mid2)["status"] == "failed"
    assert (config.audio_dir() / "k2.wav").exists()     # 失敗時保留，確保可重試


def test_no_speech_and_corrupt_audio(env, monkeypatch):
    fake_chunks(monkeypatch, n=1)
    monkeypatch.setattr(stt, "transcribe_chunk", lambda p, o, d, h="": [])
    mid = new_meeting()
    pipeline.run_meeting(mid)
    m = db.get_meeting(mid)
    assert m["status"] == "failed" and m["error_message"] == "未偵測到可辨識的語音"

    monkeypatch.undo()
    monkeypatch.setattr(config, "DATA_DIR", env)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    bad = new_meeting("bad", "bad.wav", make=False)
    pipeline.run_meeting(bad)
    m = db.get_meeting(bad)
    assert (m["status"], m["failed_stage"]) == ("failed", "transcribing")


def test_duration_over_limit(env, monkeypatch):
    mid = new_meeting()
    monkeypatch.setattr(config, "MAX_DURATION_MIN", 0)
    pipeline.run_meeting(mid)
    assert db.get_meeting(mid)["status"] == "failed"


def test_repair_interrupted_stage_rules(env):
    new_meeting("a")                                    # 音檔、尚未轉寫 → transcribing
    db.create_meeting(id="b", title="t", meeting_date="2026-11-12", participants=[], audio_path="",
                      duration_sec=None, input_type="transcript", segments=[seg(0, "x")])
    new_meeting("c")
    db.mark_transcript_complete("c", "summarizing")     # 摘要中被中斷 → summarizing
    assert db.repair_interrupted() == 3
    stages = {i: db.get_meeting(i)["failed_stage"] for i in "abc"}
    assert stages == {"a": "transcribing", "b": "summarizing", "c": "summarizing"}


def test_second_meeting_stays_queued_until_lock_released(env, monkeypatch):
    mid = new_meeting()
    fake_chunks(monkeypatch, n=1)
    monkeypatch.setattr(stt, "transcribe_chunk", lambda p, o, d, h="": [seg(0, "字")])
    monkeypatch.setattr(llm, "summarize", lambda t, participants=None, **kw: good_output())
    stt.TRANSCRIBE_LOCK.acquire()
    t = threading.Thread(target=pipeline.run_meeting, args=(mid,))
    t.start()
    time.sleep(0.5)
    assert db.get_meeting(mid)["status"] == "queued"
    stt.TRANSCRIBE_LOCK.release()
    t.join(10)
    assert db.get_meeting(mid)["status"] == "done"


# ---------- 資料庫：遷移、列表、刪除（H-3） ----------

def _p0_db(path):
    """建立 P0 版本的資料庫（只有第一步遷移）並放入資料。"""
    conn = sqlite3.connect(path, isolation_level=None)
    db.MIGRATIONS[0](conn)
    conn.execute("INSERT INTO meetings (id,title,meeting_date,audio_path,status,created_at,updated_at)"
                 " VALUES ('old','舊會議','2026-01-01','/x.wav','done','t','t')")
    conn.execute("INSERT INTO transcript_segments (meeting_id,idx,start_sec,end_sec,text) VALUES ('old',0,0,1,'舊')")
    conn.execute("INSERT INTO action_items (meeting_id,task,source_sec) VALUES ('old','舊待辦',65)")
    conn.close()


def test_migrates_p0_database_keeping_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    tmp_path.mkdir(exist_ok=True)
    _p0_db(config.db_path())
    db.init_db()
    db.init_db()                                          # 重複啟動不重跑
    conn = sqlite3.connect(config.db_path())
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
    conn.close()
    m = db.get_meeting("old")
    assert m["transcript_complete"] is True and m["input_type"] == "audio" and m["has_timestamps"] is True
    r = db.get_result("old")
    assert r["action_items"][0]["source_sec"] == 65 and r["action_items"][0]["source_idx"] is None


def test_failed_migration_rolls_back(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    _p0_db(config.db_path())

    def bad(c):
        c.execute("ALTER TABLE meetings ADD COLUMN extra TEXT")
        raise RuntimeError("boom")

    monkeypatch.setattr(db, "MIGRATIONS", [db.MIGRATIONS[0], bad])
    with pytest.raises(RuntimeError):
        db.init_db()
    conn = sqlite3.connect(config.db_path())
    cols = [r[1] for r in conn.execute("PRAGMA table_info(meetings)")]
    assert "extra" not in cols and conn.execute("PRAGMA user_version").fetchone()[0] == 1
    conn.close()


def test_list_pagination_and_status_filter(env):
    for i in range(25):
        db.create_meeting(id=f"m{i:02d}", title=f"t{i}", meeting_date=f"2026-11-{(i % 28) + 1:02d}",
                          participants=[], audio_path="", duration_sec=None)
    items, total = db.list_meetings(limit=20, offset=0, status=None)
    assert total == 25 and len(items) == 20
    items2, _ = db.list_meetings(limit=20, offset=20, status=None)
    assert len(items2) == 5
    ids = [m["id"] for m in items + items2]
    assert len(set(ids)) == 25
    dates = [m["meeting_date"] for m in items + items2]
    assert dates == sorted(dates, reverse=True)
    assert db.list_meetings(limit=20, offset=0, status="done")[1] == 0


def test_delete_cascades_everything(env):
    mid = new_meeting()
    db.append_segments(mid, [seg(0, "a"), seg(1, "b")], chunks_done=1)
    db.save_summary(mid, "s", ["k"], [{"owner": "x", "task": "t", "due": None, "source_idx": 0, "source_sec": 0.0}],
                    [{"content": "d", "source_idx": None, "source_sec": None}])
    path = db.delete_meeting(mid)
    assert path.endswith("a.wav") and db.get_meeting(mid) is None
    with db.connect() as c:
        for table in ("transcript_segments", "summaries", "action_items", "decisions"):
            assert c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_append_segments_indexes_are_contiguous_and_toggle_done(env):
    mid = new_meeting()
    db.append_segments(mid, [seg(0, "a"), seg(1, "b")], chunks_done=1)
    db.append_segments(mid, [seg(2, "c")], chunks_done=2)
    assert [s["idx"] for s in db.get_segments(mid)] == [0, 1, 2]
    db.save_summary(mid, "s", ["k"], [{"owner": "x", "task": "t", "due": None, "source_idx": None, "source_sec": None}], [])
    item = db.get_result(mid)["action_items"][0]
    assert item["source_sec"] is None and item["is_done"] is False
    assert db.set_action_done(mid, item["id"], True)["is_done"] is True
    assert db.set_action_done(mid, 9999, True) is None


def test_cleanup_orphans(env):
    mid = new_meeting()
    orphan = config.audio_dir() / "orphan.wav"
    orphan.write_bytes(b"x")
    (config.tmp_dir() / "leftover.wav").write_bytes(b"x")
    (config.tmp_dir() / "dir").mkdir()
    maintenance.cleanup_orphans()
    assert not orphan.exists() and not list(config.tmp_dir().iterdir())
    assert (config.audio_dir() / "a.wav").exists() and db.get_meeting(mid)


# ---------- 匯出 ----------

def test_export_markdown_and_filename(env):
    mid = new_meeting()
    db.append_segments(mid, [{"start": 0, "end": 1, "text": "你好"}, {"start": 65, "end": 66, "text": "再見"}], chunks_done=1)
    db.save_summary(mid, "總結", ["a"], [{"owner": "小明", "task": "a|b\nc", "due": None, "source_idx": 1, "source_sec": 65.0}], [])
    m = db.get_meeting(mid)
    md = export.build_markdown(m, db.get_result(mid))
    assert md.startswith("# 測試\n- 日期：2026-11-12\n- 參與者：未填")
    assert "| 小明 | a\\|b c | - | 01:05 |" in md
    assert "## 決議事項\n本次未擷取到" in md and "[01:05] 再見" in md
    assert export.export_filename({"title": 'a/b:c "d"', "meeting_date": "2026-11-12"}) == "2026-11-12_a_b_c_d.md"
    assert export.export_filename(m, "txt", "逐字稿") == "2026-11-12_測試_逐字稿.txt"


def test_export_without_timestamps_has_no_zero_time():
    meeting = {"title": "t", "meeting_date": "2026-11-12", "participants": [], "has_timestamps": False}
    result = {"summary": {"overview": "o", "key_points": ["k"]},
              "action_items": [{"owner": "a", "task": "t", "due": None, "source_idx": 1, "source_sec": 0.0},
                               {"owner": "b", "task": "u", "due": None, "source_idx": None, "source_sec": None}],
              "decisions": [{"content": "d", "source_idx": 0, "source_sec": 0.0}],
              "transcript": [{"idx": 0, "start_sec": 0, "end_sec": 0, "speaker": "小明", "text": "你好"},
                             {"idx": 1, "start_sec": 0, "end_sec": 0, "speaker": None, "text": "再見"}]}
    md = export.build_markdown(meeting, result)
    assert "00:00" not in md and "| a | t | - | #2 |" in md and "來源未確認" in md
    assert "[#1] 小明：你好" in md and "（#1）" in md


def test_transcript_txt_and_srt():
    segs = [{"idx": 0, "start_sec": 0, "end_sec": 2.5, "speaker": "小明", "text": "你好"},
            {"idx": 1, "start_sec": 3661.2, "end_sec": 3661.2, "speaker": None, "text": "再見"}]
    assert export.build_transcript_txt(segs, True) == "[00:00] 小明：你好\n[61:01] 再見\n"
    assert export.build_transcript_txt(segs, True, timestamps=False) == "小明：你好\n再見\n"
    srt = export.build_srt(segs)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:02,500\n小明：你好\n")
    assert "2\n01:01:01,200 --> 01:01:01,700\n再見" in srt
