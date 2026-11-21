"""S0-A PR 1：拆路由後，各路由模組是否各自掛載、各自負責對的端點（個別功能檢測）。"""
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import main  # noqa: E402
from app.routes import (export_routes, health, items, meetings_core, meetings_manage,  # noqa: E402
                        pipeline_ctl)

# 每個路由模組應該提供的端點（方法, 路徑）
OWNERSHIP = {
    meetings_core: {("POST", "/api/meetings"), ("GET", "/api/meetings"),
                    ("GET", "/api/meetings/{meeting_id}")},
    meetings_manage: {("PATCH", "/api/meetings/{meeting_id}"), ("DELETE", "/api/meetings/{meeting_id}"),
                      ("DELETE", "/api/meetings/{meeting_id}/audio")},
    pipeline_ctl: {("POST", "/api/meetings/{meeting_id}/retry"),
                   ("POST", "/api/meetings/{meeting_id}/summarize")},
    items: {("PATCH", "/api/meetings/{meeting_id}/action-items/{item_id}")},
    export_routes: {("GET", "/api/meetings/{meeting_id}/export.md"),
                    ("GET", "/api/meetings/{meeting_id}/export.{ext}"),   # S0-A PR 4：通用匯出端點
                    ("GET", "/api/meetings/{meeting_id}/transcript.txt"),
                    ("GET", "/api/meetings/{meeting_id}/transcript.srt")},
    health: {("GET", "/api/health")},
}


def _endpoints(routes) -> set[tuple[str, str]]:
    return {(m, r.path) for r in routes if isinstance(r, APIRoute) for m in r.methods}


@pytest.mark.parametrize("module", OWNERSHIP, ids=lambda m: m.__name__.rsplit(".", 1)[-1])
def test_each_route_module_owns_its_endpoints(module):
    assert _endpoints(module.router.routes) == OWNERSHIP[module]


def test_auto_mount_finds_all_route_modules_and_skips_private():
    mounted = main.include_route_modules(FastAPI())
    # 子集合檢查：其他模組新增 routes/<模組>.py 時不需要修改這個測試（規格書 §3.1）
    assert set(m.__name__.rsplit(".", 1)[-1] for m in OWNERSHIP) <= set(mounted)
    assert mounted == sorted(mounted)
    assert not any(name.startswith("_") for name in mounted)


def test_retry_txt_download_and_delete_audio_without_ffmpeg(tmp_path, monkeypatch):
    """補足覆蓋：retry、.txt 下載成功、刪音檔成功這三條路徑，在既有測試中只出現在需要 ffmpeg 的
    音檔案例裡。這裡改用「貼上逐字稿」的會議走同樣的路由，沒有安裝 ffmpeg 也能檢測。"""
    import time

    from fastapi.testclient import TestClient

    from app import config, db
    from app.services import gemini, llm
    from helpers import good_output

    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    db.init_db()
    client = TestClient(main.app)

    def wait(mid):
        for _ in range(100):
            m = client.get(f"/api/meetings/{mid}").json()
            if m["status"] in ("done", "failed", "transcribed"):
                return m
            time.sleep(0.05)
        return m

    def boom(text, participants=None, **kw):
        raise gemini.GeminiError("x")

    monkeypatch.setattr(llm, "summarize", boom)
    mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 你好\n[00:05] 再見"}).json()["id"]
    assert wait(mid)["status"] == "failed"

    # export_routes：摘要失敗時逐字稿 .txt 仍可下載
    r = client.get(f"/api/meetings/{mid}/transcript.txt")
    assert r.status_code == 200 and "你好" in r.text and r.headers["X-Transcript-Complete"] == "true"

    # meetings_manage：逐字稿輸入的會議沒有音檔，刪音檔回 200 且 audio_available 為 False
    r = client.delete(f"/api/meetings/{mid}/audio")
    assert r.status_code == 200 and r.json() == {"id": mid, "audio_available": False}

    # pipeline_ctl：失敗的會議可重試，成功後不能再重試
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output())
    r = client.post(f"/api/meetings/{mid}/retry")
    assert r.status_code == 202 and r.json()["status"] == "queued"
    assert wait(mid)["status"] == "done"
    assert client.post(f"/api/meetings/{mid}/retry").status_code == 409


def test_no_endpoint_registered_twice_and_app_serves_these():
    # 各模組之間不得重複註冊同一個（方法, 路徑）
    pairs = [(m, r.path) for mod in OWNERSHIP for r in mod.router.routes
             if isinstance(r, APIRoute) for m in r.methods]
    assert len(pairs) == len(set(pairs))
    # 應用程式對外提供的端點＝各模組的聯集（用公開的 OpenAPI 檢查；
    # FastAPI 0.165 起 app.routes 內是包裝過的 router，不直接列出 APIRoute）
    served = {(m.upper(), p) for p, ops in main.app.openapi()["paths"].items() for m in ops}
    # 子集合檢查：基線端點都在；其他模組新增的端點不影響這個測試
    assert set().union(*OWNERSHIP.values()) <= served


def test_no_single_level_fixed_path_under_meetings():
    """S0A-003：GET /api/meetings/{meeting_id} 會先比對到 /api/meetings/<固定字>，
    所以 /api/meetings/ 底下不得有單層的固定路徑（例：/api/meetings/search）；請改用 /api/<模組>/…。"""
    import re
    bad = [p for p in main.create_app().openapi()["paths"] if re.fullmatch(r"/api/meetings/[^/{]+", p)]
    assert bad == [], f"這些路徑會被 /api/meetings/{{meeting_id}} 搶先比對：{bad}"
