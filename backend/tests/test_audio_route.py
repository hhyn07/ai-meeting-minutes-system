"""M03：GET／HEAD /api/meetings/{id}/audio。需要 fastapi＋httpx＋ffmpeg（pip install -r requirements-dev.txt）。

內容比對用「真實的 ffmpeg 產生的音檔」：回應的位元組必須與磁碟上檔案的對應區段完全相同。
"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db, deps  # noqa: E402
from app.main import app  # noqa: E402

from helpers import new_meeting  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    return TestClient(app)  # 不進入 lifespan


def audio_bytes(mid):
    return Path(db.get_meeting(mid)["audio_path"]).read_bytes()


def test_full_audio_200_and_matches_file(client):
    mid = new_meeting(seconds=3)
    r = client.get(f"/api/meetings/{mid}/audio")
    assert r.status_code == 200 and r.content == audio_bytes(mid)
    assert r.headers["content-type"] == "audio/wav" and r.headers["accept-ranges"] == "bytes"
    assert r.headers["content-length"] == str(len(r.content))


@pytest.mark.parametrize("header,sl", [
    ("bytes=0-99", slice(0, 100)),
    ("bytes=1000-", slice(1000, None)),
    ("bytes=-256", slice(-256, None)),
    ("bytes=44-45", slice(44, 46)),
])
def test_range_returns_206_with_exact_slice(client, header, sl):
    """驗收 4：瀏覽器拖曳進度時伺服器回 206。"""
    mid = new_meeting(seconds=3)
    data = audio_bytes(mid)
    r = client.get(f"/api/meetings/{mid}/audio", headers={"Range": header})
    assert r.status_code == 206 and r.content == data[sl]
    start, end = (len(data) - len(r.content), len(data) - 1) if header.startswith("bytes=-") else (
        sl.start, sl.start + len(r.content) - 1)
    assert r.headers["content-range"] == f"bytes {start}-{end}/{len(data)}"


def test_invalid_range_416(client):
    mid = new_meeting()
    size = len(audio_bytes(mid))
    r = client.get(f"/api/meetings/{mid}/audio", headers={"Range": f"bytes={size}-"})
    assert r.status_code == 416 and r.headers["content-range"] == f"bytes */{size}"
    assert r.json()["error"]["code"] == "RANGE_NOT_SATISFIABLE"


def test_head_returns_headers_only(client):
    mid = new_meeting()
    size = len(audio_bytes(mid))
    r = client.head(f"/api/meetings/{mid}/audio")
    assert r.status_code == 200 and r.content == b"" and r.headers["content-length"] == str(size)


def test_mp3_audio_is_served_as_audio_mpeg(client):
    mid = new_meeting(name="a.mp3", make=False)
    p = Path(db.get_meeting(mid)["audio_path"])
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", str(p)], check=True)
    r = client.get(f"/api/meetings/{mid}/audio", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206 and r.headers["content-type"] == "audio/mpeg" and r.content == p.read_bytes()[:10]


def test_unknown_meeting_is_404(client):
    r = client.get("/api/meetings/nope/audio")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_transcript_input_meeting_is_404(client):
    """驗收 3：逐字稿輸入的會議沒有音檔。"""
    db.create_meeting(id="t1", title="t", meeting_date="2026-11-12", participants=[], audio_path="", duration_sec=None,
                      input_type="transcript", segments=[{"start": 0.0, "end": 1.0, "text": "你好"}])
    r = client.get("/api/meetings/t1/audio")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_deleted_audio_is_404(client):
    """驗收 3：音檔已刪除（audio_path 被清空）。"""
    mid = new_meeting()
    path = Path(db.get_meeting(mid)["audio_path"])
    db.mark_audio_deleted(mid)
    path.unlink()
    assert client.get(f"/api/meetings/{mid}/audio").status_code == 404


def test_file_missing_on_disk_is_404(client):
    mid = new_meeting()
    Path(db.get_meeting(mid)["audio_path"]).unlink()
    r = client.get(f"/api/meetings/{mid}/audio")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_path_outside_audio_dir_is_refused(client, tmp_path):
    """資料庫被竄改成指向其他檔案時，不能把它串流出去（縱深防禦）。"""
    secret = tmp_path / "secret.wav"
    secret.write_bytes(b"secret")
    db.create_meeting(id="x1", title="t", meeting_date="2026-11-12", participants=[], audio_path=str(secret), duration_sec=1)
    r = client.get("/api/meetings/x1/audio")
    assert r.status_code == 404 and b"secret" not in r.content
    link = config.audio_dir() / "link.wav"
    link.symlink_to(secret)                         # 音檔資料夾裡的符號連結指到外面：同樣拒絕
    db.create_meeting(id="x2", title="t", meeting_date="2026-11-12", participants=[], audio_path=str(link), duration_sec=1)
    assert client.get("/api/meetings/x2/audio").status_code == 404


@pytest.mark.parametrize("status", db.PROCESSING)
def test_processing_meeting_can_still_stream_audio(client, status):
    mid = new_meeting()
    db.set_status(mid, status)
    assert client.get(f"/api/meetings/{mid}/audio").status_code == 200


def test_scope_hides_other_owners_meetings(client, monkeypatch):
    """K3：M17 啟用登入後，別人的會議音檔與不存在一樣回 404。"""
    mid = new_meeting()
    monkeypatch.setattr(deps, "scope", lambda: deps.Scope(owner_id=7))
    assert client.get(f"/api/meetings/{mid}/audio").status_code == 404


def test_error_response_never_contains_server_paths(client, tmp_path):
    mid = new_meeting()
    Path(db.get_meeting(mid)["audio_path"]).unlink()
    assert str(tmp_path) not in client.get(f"/api/meetings/{mid}/audio").text


def test_logs_do_not_contain_paths(client, tmp_path, caplog):
    secret = tmp_path / "outside.wav"
    secret.write_bytes(b"x")
    db.create_meeting(id="x3", title="t", meeting_date="2026-11-12", participants=[], audio_path=str(secret), duration_sec=1)
    with caplog.at_level("DEBUG"):
        client.get("/api/meetings/x3/audio")
    assert str(tmp_path) not in caplog.text
