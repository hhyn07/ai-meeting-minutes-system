"""M03：音檔路由與既有端點的整合（完整應用）。需要 fastapi＋httpx＋ffmpeg。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db  # noqa: E402
from app.main import app  # noqa: E402

from helpers import new_meeting  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    return TestClient(app)


def test_audio_route_is_mounted_without_touching_shared_files(client):
    """路由由 main.py 自動掛載；GET（M03）與 DELETE（基線）共用同一個路徑。"""
    methods = set(app.openapi()["paths"]["/api/meetings/{meeting_id}/audio"])
    assert {"get", "delete"} <= methods


def test_audio_available_flag_matches_streaming_and_delete(client):
    mid = new_meeting()
    db.mark_transcript_complete(mid, "done")           # 逐字稿完成後才允許刪除音檔（基線規則）
    assert client.get(f"/api/meetings/{mid}").json()["audio_available"] is True
    assert client.get(f"/api/meetings/{mid}/audio").status_code == 200
    assert client.delete(f"/api/meetings/{mid}/audio").status_code == 200
    assert client.get(f"/api/meetings/{mid}").json()["audio_available"] is False
    assert client.get(f"/api/meetings/{mid}/audio").status_code == 404


def test_audio_stays_playable_while_transcript_incomplete(client):
    """逐字稿未完成時音檔不能刪（基線 409），仍可播放。"""
    mid = new_meeting()
    db.set_status(mid, "failed")
    assert client.delete(f"/api/meetings/{mid}/audio").status_code == 409
    assert client.get(f"/api/meetings/{mid}/audio").status_code == 200


def test_deleting_meeting_removes_audio_then_stream_is_404(client):
    mid = new_meeting()
    db.set_status(mid, "failed")
    path = Path(db.get_meeting(mid)["audio_path"])
    assert client.get(f"/api/meetings/{mid}/audio").status_code == 200
    assert client.delete(f"/api/meetings/{mid}").status_code == 204
    assert not path.exists() and client.get(f"/api/meetings/{mid}/audio").status_code == 404
