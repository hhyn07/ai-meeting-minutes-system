"""API 測試；需安裝 fastapi 與 httpx（pip install -r requirements-dev.txt）。"""
import subprocess
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas import LLMOutput  # noqa: E402
from app.services import llm, stt  # noqa: E402

GOOD = LLMOutput.model_validate({
    "overview": "摘要", "key_points": ["a", "b", "c"],
    "action_items": [], "decisions": [{"content": "決定", "source_sec": 3}],
})


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    monkeypatch.setattr(stt, "transcribe", lambda wav: [{"start": 0, "end": 1, "text": "你好"}])
    monkeypatch.setattr(llm, "summarize", lambda text: GOOD)
    return TestClient(app)  # 不進入 lifespan，避免預載模型


def wav_bytes(tmp_path, seconds=2):
    p = tmp_path / "s.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=440:duration={seconds}", str(p)], check=True)
    return p.read_bytes()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and "stt_ready" in r.json()


def test_reject_txt(client):
    r = client.post("/api/meetings", files={"file": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "UNSUPPORTED_FORMAT"


def test_reject_fake_audio(client):
    r = client.post("/api/meetings", files={"file": ("a.mp3", b"not audio", "audio/mpeg")})
    assert r.status_code == 415


def test_reject_too_large(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 0)
    r = client.post("/api/meetings", files={"file": ("a.wav", b"x" * 10, "audio/wav")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_reject_too_long(client, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MAX_DURATION_MIN", 0)
    r = client.post("/api/meetings", files={"file": ("a.wav", wav_bytes(tmp_path), "audio/wav")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "DURATION_TOO_LONG"
    assert not list(config.audio_dir().glob("*"))  # 被拒絕的檔案不留下


def test_validation_errors(client, tmp_path):
    f = {"file": ("a.wav", wav_bytes(tmp_path), "audio/wav")}
    assert client.post("/api/meetings", files=f, data={"title": "  "}).json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.post("/api/meetings", files=f, data={"meeting_date": "2026/01/01"}).status_code == 422
    assert client.post("/api/meetings", files=f, data={"participants": ",".join("p" * 1 + str(i) for i in range(21))}).status_code == 422


def test_full_flow_export_and_not_found(client, tmp_path):
    r = client.post("/api/meetings", files={"file": ("會議.wav", wav_bytes(tmp_path), "audio/wav")},
                    data={"participants": "小明, 小華"})
    assert r.status_code == 201
    mid = r.json()["id"]
    for _ in range(50):  # TestClient 會在回應後執行背景任務
        m = client.get(f"/api/meetings/{mid}").json()
        if m["status"] in ("done", "failed"):
            break
        time.sleep(0.1)
    assert m["status"] == "done" and m["title"] == "會議" and m["participants"] == ["小明", "小華"]
    assert m["transcript"][0]["text"] == "你好" and m["decisions"][0]["content"] == "決定"
    e = client.get(f"/api/meetings/{mid}/export.md")
    assert e.status_code == 200 and e.headers["content-type"].startswith("text/markdown")
    assert "attachment" in e.headers["content-disposition"] and "# 會議" in e.text
    assert client.post(f"/api/meetings/{mid}/retry").status_code == 409
    assert client.get("/api/meetings/nope").json()["error"]["code"] == "NOT_FOUND"
