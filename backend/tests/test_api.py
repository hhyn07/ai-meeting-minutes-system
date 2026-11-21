"""API 測試；需安裝 fastapi 與 httpx（pip install -r requirements-dev.txt）。STT 與 LLM 皆 mock。"""
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import audio, llm, stt  # noqa: E402

from helpers import good_output, make_wav  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    db.init_db()
    monkeypatch.setattr(stt, "transcribe_chunk",
                        lambda path, offset, duration, hint="": [{"start": offset, "end": offset + 1, "text": "你好"}])
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output(
        action_items=[{"owner": "小明", "task": "做事", "due": None, "source_idx": 0}], decisions=[]))
    return TestClient(app)  # 不進入 lifespan


def wav_bytes(tmp_path, seconds=2):
    p = tmp_path / "s.wav"
    make_wav(p, seconds)
    return p.read_bytes()


def wait_for(client, mid, states=("done", "failed", "transcribed")):
    for _ in range(100):  # TestClient 會在回應後執行背景任務
        m = client.get(f"/api/meetings/{mid}").json()
        if m["status"] in states:
            return m
        time.sleep(0.1)
    return m


def test_health_reports_gemini_configuration(client, monkeypatch):
    h = client.get("/api/health").json()
    assert h["llm_configured"] is True and h["stt_provider"] == "gemini" and "stt_ready" not in h
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    assert client.get("/api/health").json()["llm_configured"] is False


def test_reject_bad_audio_inputs(client, monkeypatch, tmp_path):
    r = client.post("/api/meetings", files={"file": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "UNSUPPORTED_FORMAT"
    assert client.post("/api/meetings", files={"file": ("a.mp3", b"not audio", "audio/mpeg")}).status_code == 415
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 0)
    r = client.post("/api/meetings", files={"file": ("a.wav", b"x" * 10, "audio/wav")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "FILE_TOO_LARGE"
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 120)
    monkeypatch.setattr(config, "MAX_DURATION_MIN", 0)
    r = client.post("/api/meetings", files={"file": ("a.wav", wav_bytes(tmp_path), "audio/wav")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "DURATION_TOO_LONG"
    assert not list(config.audio_dir().glob("*"))


def test_exactly_one_input_required(client, tmp_path):
    assert client.post("/api/meetings", data={}).status_code == 422
    r = client.post("/api/meetings", data={"transcript_text": "你好"},
                    files={"file": ("a.wav", wav_bytes(tmp_path), "audio/wav")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_validation_errors(client):
    d = {"transcript_text": "你好"}
    assert client.post("/api/meetings", data={**d, "title": "  "}).json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.post("/api/meetings", data={**d, "meeting_date": "2026/01/01"}).status_code == 422
    names = ",".join(f"p{i}" for i in range(21))
    assert client.post("/api/meetings", data={**d, "participants": names}).status_code == 422


def test_audio_flow_shows_transcript_download_and_export(client, tmp_path):
    r = client.post("/api/meetings", files={"file": ("會議.wav", wav_bytes(tmp_path), "audio/wav")},
                    data={"participants": "小明, 小華"})
    assert r.status_code == 201
    mid = r.json()["id"]
    m = wait_for(client, mid)
    assert m["status"] == "done" and m["title"] == "會議" and m["participants"] == ["小明", "小華"]
    assert m["transcript_complete"] and m["transcript"][0]["text"] == "你好"
    assert m["action_items"][0]["source_sec"] == 0 and m["audio_available"] is True
    e = client.get(f"/api/meetings/{mid}/export.md")
    assert e.status_code == 200 and "attachment" in e.headers["content-disposition"] and "# 會議" in e.text
    t = client.get(f"/api/meetings/{mid}/transcript.txt")
    assert t.status_code == 200 and "[00:00] 你好" in t.text and t.headers["x-transcript-complete"] == "true"
    assert "你好" in client.get(f"/api/meetings/{mid}/transcript.txt?timestamps=false").text
    assert "-->" in client.get(f"/api/meetings/{mid}/transcript.srt").text
    assert client.post(f"/api/meetings/{mid}/retry").status_code == 409


def test_transcript_available_while_summary_not_done(client, tmp_path, monkeypatch):
    """摘要失敗時，逐字稿仍可從詳情與下載端點取得。"""
    from app.services import gemini

    def boom(text, participants=None, **kw):
        raise gemini.GeminiError("Gemini 金鑰無效或沒有權限（HTTP 401）")

    monkeypatch.setattr(llm, "summarize", boom)
    mid = client.post("/api/meetings", files={"file": ("a.wav", wav_bytes(tmp_path), "audio/wav")}).json()["id"]
    m = wait_for(client, mid)
    assert m["status"] == "failed" and m["failed_stage"] == "summarizing"
    assert m["transcript_complete"] and m["transcript"][0]["text"] == "你好" and m["summary"] is None
    assert client.get(f"/api/meetings/{mid}/transcript.txt").status_code == 200
    assert client.get(f"/api/meetings/{mid}/export.md").status_code == 409


def test_transcript_only_then_summarize(client):
    mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 你好\n[00:05] 再見", "summarize": "false"}).json()["id"]
    m = wait_for(client, mid)
    assert m["status"] == "transcribed" and len(m["transcript"]) == 2 and m["summary"] is None
    assert client.post(f"/api/meetings/{mid}/summarize").status_code == 202
    assert wait_for(client, mid)["status"] == "done"
    assert client.post(f"/api/meetings/{mid}/summarize").status_code == 409


def test_paste_srt_vtt_txt_and_no_timestamps(client):
    srt = "1\n00:00:01,000 --> 00:00:02,000\n你好\n"
    for name, body in [("a.srt", srt), ("a.vtt", "WEBVTT\n\n00:01.000 --> 00:02.000\n你好\n"), ("a.txt", "[00:01] 你好")]:
        r = client.post("/api/meetings", files={"transcript_file": (name, body.encode(), "text/plain")})
        assert r.status_code == 201, name
        assert wait_for(client, r.json()["id"])["status"] == "done"
    mid = client.post("/api/meetings", data={"transcript_text": "第一行\n第二行"}).json()["id"]
    m = wait_for(client, mid)
    assert m["has_timestamps"] is False and m["input_type"] == "transcript" and m["audio_available"] is False
    assert "00:00" not in client.get(f"/api/meetings/{mid}/export.md").text
    assert client.get(f"/api/meetings/{mid}/transcript.srt").status_code == 409


def test_transcript_input_errors(client):
    r = client.post("/api/meetings", data={"transcript_text": "   \n  "})
    assert r.status_code == 422                                         # 空白視為沒有提供
    r = client.post("/api/meetings", files={"transcript_file": ("a.vtt", b"WEBVTT\n\n", "text/vtt")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "TRANSCRIPT_EMPTY"
    assert client.post("/api/meetings", files={"transcript_file": ("a.doc", b"x", "x/y")}).status_code == 415
    assert client.post("/api/meetings", files={"transcript_file": ("a.txt", "你好".encode("big5"), "text/plain")}).status_code == 422
    r = client.post("/api/meetings", data={"transcript_text": "x" * (config.MAX_TRANSCRIPT_KB * 1024 + 1)})
    assert r.status_code == 413


def test_queue_full(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_QUEUED", 2)
    for i in range(2):
        db.create_meeting(id=f"q{i}", title="t", meeting_date="2026-11-12", participants=[], audio_path="", duration_sec=None)
    r = client.post("/api/meetings", data={"transcript_text": "你好"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "QUEUE_FULL"


def test_list_patch_delete(client, tmp_path):
    ids = [client.post("/api/meetings", data={"transcript_text": f"內容{i}", "title": f"會議{i}",
                                              "meeting_date": f"2026-11-{i + 1:02d}"}).json()["id"] for i in range(25)]
    page1 = client.get("/api/meetings?limit=20").json()
    assert page1["total"] == 25 and len(page1["items"]) == 20 and page1["items"][0]["title"] == "會議24"
    assert len(client.get("/api/meetings?limit=20&offset=20").json()["items"]) == 5
    assert client.get("/api/meetings?status=bogus").status_code == 422
    assert client.get("/api/meetings?limit=500").status_code == 422
    assert page1["items"][0]["action_total"] == 1

    mid = ids[0]
    assert client.patch(f"/api/meetings/{mid}", json={"title": "新標題", "participants": ["甲", "乙"]}).status_code == 200
    m = client.get(f"/api/meetings/{mid}").json()
    assert m["title"] == "新標題" and m["participants"] == ["甲", "乙"]
    from urllib.parse import quote
    assert quote("新標題") in client.get(f"/api/meetings/{mid}/export.md").headers["content-disposition"]
    assert client.patch(f"/api/meetings/{mid}", json={"title": " "}).status_code == 422
    assert client.patch(f"/api/meetings/{mid}", json={}).status_code == 422

    assert client.delete(f"/api/meetings/{mid}").status_code == 204
    assert client.get(f"/api/meetings/{mid}").status_code == 404
    assert client.get(f"/api/meetings/{mid}/export.md").status_code == 404


def test_processing_meetings_cannot_be_modified_or_deleted(client):
    db.create_meeting(id="busy", title="t", meeting_date="2026-11-12", participants=[], audio_path="", duration_sec=None)
    db.set_status("busy", "transcribing")
    assert client.patch("/api/meetings/busy", json={"title": "x"}).status_code == 409
    assert client.delete("/api/meetings/busy").status_code == 409
    assert client.delete("/api/meetings/busy/audio").status_code == 409


def test_delete_removes_audio_and_keep_audio_false(client, tmp_path):
    mid = client.post("/api/meetings", files={"file": ("a.wav", wav_bytes(tmp_path), "audio/wav")}).json()["id"]
    wait_for(client, mid)
    assert len(list(config.audio_dir().glob("*"))) == 1
    assert client.delete(f"/api/meetings/{mid}/audio").status_code == 200
    m = client.get(f"/api/meetings/{mid}").json()
    assert m["audio_available"] is False and m["status"] == "done" and not list(config.audio_dir().glob("*"))

    mid2 = client.post("/api/meetings", files={"file": ("b.wav", wav_bytes(tmp_path), "audio/wav")},
                       data={"keep_audio": "false"}).json()["id"]
    assert wait_for(client, mid2)["audio_available"] is False
    assert client.delete(f"/api/meetings/{mid2}").status_code == 204


def test_toggle_action_item(client):
    mid = client.post("/api/meetings", data={"transcript_text": "你好"}).json()["id"]
    m = wait_for(client, mid)
    item = m["action_items"][0]
    r = client.patch(f"/api/meetings/{mid}/action-items/{item['id']}", json={"is_done": True})
    assert r.status_code == 200 and r.json()["is_done"] is True
    assert client.get("/api/meetings").json()["items"][0]["action_done"] == 1
    assert client.patch(f"/api/meetings/{mid}/action-items/9999", json={"is_done": True}).status_code == 404


def test_not_found(client):
    assert client.get("/api/meetings/nope").json()["error"]["code"] == "NOT_FOUND"
    assert client.get("/api/meetings/nope/transcript.txt").status_code == 404
