"""M01 語意驗證的端到端測試：外掛登記 → 管線（mock LLM）→ GET /meetings/{id}。

純函式與邊界測試在 test_validators.py；這裡只驗證「接上主流程之後」的行為（需要 FastAPI）。
"""
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db, hooks, main  # noqa: E402
from app.services import llm  # noqa: E402

from helpers import good_output  # noqa: E402

SEG_TEXT = "[00:01] 小明：測試資料我下週五前補齊\n[00:05] 小華：前端這週完成\n[00:09] 小明：好的"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    db.init_db()
    return TestClient(main.app)


def _run(client, monkeypatch, output):
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: output)
    mid = client.post("/api/meetings", data={"transcript_text": SEG_TEXT, "participants": "小明,小華"}).json()["id"]
    for _ in range(100):
        m = client.get(f"/api/meetings/{mid}").json()
        if m["status"] in ("done", "failed"):
            return m
        time.sleep(0.05)
    return m


def test_plugin_is_loaded_by_the_app():
    pp = hooks._state["postprocessors"]
    assert 200 in pp and 300 in pp
    assert any(fn.__module__.endswith("validators") for fn in hooks._state["meeting_views"])


def test_pipeline_applies_owner_due_and_dedup_rules(client, monkeypatch):
    out = good_output(
        action_items=[
            {"owner": "路人甲", "task": "補齊測試資料", "due": "下週五", "source_idx": 0},   # 負責人不明
            {"owner": "小華", "task": "完成前端畫面", "due": "12月1日", "source_idx": 1},    # 期限沒依據
            {"owner": "小華", "task": "完成前端畫面。", "due": None, "source_idx": 1},       # 重複
        ],
        decisions=[{"content": "決定", "source_idx": 0}])
    m = _run(client, monkeypatch, out)
    assert m["status"] == "done"
    items = [(a["owner"], a["task"], a["due"]) for a in m["action_items"]]
    assert items == [("未指定", "補齊測試資料", "下週五"), ("小華", "完成前端畫面", None)]


def test_unverified_ratio_reported_for_done_meeting(client, monkeypatch):
    out = good_output(
        action_items=[{"owner": "小明", "task": "甲事項", "due": None, "source_idx": 99},
                      {"owner": "小明", "task": "乙另一件事", "due": None, "source_idx": 98}],
        decisions=[{"content": "決議內容完全不同", "source_idx": 0}])
    m = _run(client, monkeypatch, out)
    assert m["status"] == "done"
    assert abs(m["unverified_ratio"] - 2 / 3) < 1e-9      # 2 項來源不存在 → 未確認；1 項有效


def test_unverified_ratio_absent_while_not_done(client, monkeypatch):
    monkeypatch.setattr(llm, "summarize", lambda *a, **k: good_output())
    mid = client.post("/api/meetings", data={"transcript_text": SEG_TEXT, "summarize": "false"}).json()["id"]
    for _ in range(100):
        m = client.get(f"/api/meetings/{mid}").json()
        if m["status"] == "transcribed":
            break
        time.sleep(0.05)
    assert "unverified_ratio" not in m


def test_validator_crash_does_not_break_pipeline(client, monkeypatch):
    from app.services import validators
    monkeypatch.setattr(validators, "verify_owner", lambda *a, **k: 1 / 0)   # 隔離層：略過該步驟
    m = _run(client, monkeypatch, good_output())
    assert m["status"] == "done"
