"""S0 獨立審查後的修正（docs/modules/S0-A/PR6-review-fixes.md）。"""
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from app import config, db, hooks
from app.db import core
from app.main import app
from app.schemas import LLMOutput
from app.services import llm

from helpers import good_output


@pytest.fixture(autouse=True)
def isolated_hooks():
    saved = hooks.snapshot()
    yield
    hooks.restore(saved)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output())
    db.init_db()
    return TestClient(app)


def _wait(c, mid):
    for _ in range(100):
        m = c.get(f"/api/meetings/{mid}").json()
        if m["status"] in ("done", "failed", "transcribed"):
            return m
        time.sleep(0.05)
    return m


# ---------- 審查 1：遷移不可結束執行器的交易 ----------

def _conn(tmp_path):
    c = sqlite3.connect(tmp_path / "m.db", isolation_level=None)
    core.applied_migrations(c)
    return c


@pytest.mark.parametrize("bad", [
    lambda c: c.executescript("CREATE TABLE t1 (x INTEGER); CREATE TABLE t2 (y INTEGER);"),
    lambda c: (c.execute("CREATE TABLE t1 (x INTEGER)"), c.commit()),
    lambda c: (c.execute("CREATE TABLE t1 (x INTEGER)"), c.rollback()),
])
def test_migration_cannot_end_runner_transaction(tmp_path, bad):
    c = _conn(tmp_path)
    with pytest.raises(RuntimeError, match="遷移不可呼叫"):
        core.apply_named_migrations(c, [("20261120_999_bad", bad)])
    # 整步回滾：沒有建立資料表、沒有記錄；下次啟動可以重來
    assert c.execute("SELECT name FROM sqlite_master WHERE name IN ('t1','t2')").fetchall() == []
    assert core.applied_migrations(c) == set()
    assert not c.in_transaction


def test_migration_original_error_is_kept(tmp_path):
    c = _conn(tmp_path)

    def up(conn):
        conn.execute("CREATE TABLE t1 (x INTEGER)")
        raise ValueError("原本的錯誤")
    with pytest.raises(ValueError, match="原本的錯誤"):
        core.apply_named_migrations(c, [("20261120_999_err", up)])
    assert c.execute("SELECT name FROM sqlite_master WHERE name='t1'").fetchall() == []


# ---------- 審查 3：is_demo 對外提供 ----------

def test_is_demo_in_meeting_and_list(client):
    mid = client.post("/api/meetings", data={"transcript_text": "你好"}).json()["id"]
    _wait(client, mid)
    assert client.get(f"/api/meetings/{mid}").json()["is_demo"] is False
    conn = sqlite3.connect(config.db_path())
    with conn:
        conn.execute("UPDATE meetings SET is_demo=1 WHERE id=?", (mid,))
    conn.close()
    assert client.get(f"/api/meetings/{mid}").json()["is_demo"] is True
    assert client.get("/api/meetings").json()["items"][0]["is_demo"] is True


# ---------- 審查 7：後處理鏈的隔離 ----------

def test_postprocessor_wrong_return_type_is_skipped():
    out = good_output()
    ctx = hooks.Ctx(meeting={}, segments=[])
    expected = hooks.run_postprocessors(out, ctx)          # 只有基線（序號 100）時的結果
    hooks.add_postprocessor(lambda o, c: {"not": "LLMOutput"}, 910)
    result = hooks.run_postprocessors(out, ctx)
    assert isinstance(result, LLMOutput) and result == expected


def test_postprocessor_in_place_change_then_error_does_not_leak():
    out = good_output()

    def half(o, ctx):
        o.action_items.clear()
        raise RuntimeError("x")
    hooks.add_postprocessor(half, 910)
    result = hooks.run_postprocessors(out, hooks.Ctx(meeting={}, segments=[]))
    assert len(result.action_items) == 1 and len(out.action_items) == 1


# ---------- 審查 8：H-7，摘要階段的未預期例外不得夾帶內容 ----------

def test_unexpected_summary_error_has_no_content(client, monkeypatch, caplog):
    def boom(text, participants=None, **kw):
        raise RuntimeError(f"策略壞了，逐字稿是：{text}")
    monkeypatch.setattr(llm, "summarize", boom)
    with caplog.at_level("INFO"):
        mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 機密內容"}).json()["id"]
        m = _wait(client, mid)
    assert m["status"] == "failed" and m["failed_stage"] == "summarizing"
    assert "機密內容" not in m["error_message"] and "RuntimeError" in m["error_message"]
    logs = " ".join(r.getMessage() for r in caplog.records) + " ".join(str(r.exc_info) for r in caplog.records)
    assert "機密內容" not in logs


# ---------- 審查 9：K5，重點的 source_sec 由伺服器回填 ----------

def test_key_point_source_sec_is_backfilled_by_server(client):
    mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 你好\n[00:12] 再見"}).json()["id"]
    _wait(client, mid)
    db.save_summary(mid, "o", [
        {"text": "秒數亂給", "source_idx": 1, "source_sec": 999.0},
        {"text": "句子不存在", "source_idx": 7, "source_sec": 3.0},
        {"text": "沒有編號卻有秒數", "source_idx": None, "source_sec": 5.0},
    ], [], [])
    kp = client.get(f"/api/meetings/{mid}").json()["summary"]["key_points"]
    assert kp == [{"text": "秒數亂給", "source_idx": 1, "source_sec": 12.0},
                  {"text": "句子不存在", "source_idx": None, "source_sec": None},
                  {"text": "沒有編號卻有秒數", "source_idx": None, "source_sec": None}]


def test_key_point_source_without_timestamps_is_zero(client):
    mid = client.post("/api/meetings", data={"transcript_text": "第一句\n第二句"}).json()["id"]
    _wait(client, mid)
    db.save_summary(mid, "o", [{"text": "k", "source_idx": 1, "source_sec": 9.0}], [], [])
    assert client.get(f"/api/meetings/{mid}").json()["summary"]["key_points"][0] == \
        {"text": "k", "source_idx": 1, "source_sec": 0.0}
