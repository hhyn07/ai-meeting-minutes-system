"""S0-A PR 5b：key_points 物件形狀（契約 K6）與舊資料轉接（§5.1 驗收 4）。"""
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app
from app.services import export, llm

from helpers import good_output


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output(key_points=["重點一", "重點二"]))
    db.init_db()
    return TestClient(app)


def _wait(c, mid):
    for _ in range(100):
        m = c.get(f"/api/meetings/{mid}").json()
        if m["status"] in ("done", "failed", "transcribed"):
            return m
        time.sleep(0.05)
    return m


def _raw_key_points(mid):
    conn = sqlite3.connect(config.db_path())
    try:
        return json.loads(conn.execute("SELECT key_points FROM summaries WHERE meeting_id=?", (mid,)).fetchone()[0])
    finally:
        conn.close()


# ---------- text_items（純函式） ----------

@pytest.mark.parametrize("raw, expected", [
    (["a"], [{"text": "a", "source_idx": None, "source_sec": None}]),
    ([{"text": "b", "source_idx": 3, "source_sec": 12.5}], [{"text": "b", "source_idx": 3, "source_sec": 12.5}]),
    ([{"text": "c", "source_idx": 2, "source_sec": 7, "extra": 1}], [{"text": "c", "source_idx": 2, "source_sec": 7.0}]),
    ([{"text": "d", "source_idx": -1, "source_sec": -1}], [{"text": "d", "source_idx": None, "source_sec": None}]),
    ([{"text": "e", "source_idx": True, "source_sec": "x"}], [{"text": "e", "source_idx": None, "source_sec": None}]),
    (["", "  ", {"text": ""}, {"no_text": 1}, 5, None], []),
    (None, []),
    ("not a list", []),
])
def test_text_items(raw, expected):
    assert db.text_items(raw) == expected


# ---------- 寫入與讀取 ----------

def test_new_summary_stored_and_returned_as_objects(client):
    mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 你好"}).json()["id"]
    m = _wait(client, mid)
    assert m["status"] == "done"
    expected = [{"text": "重點一", "source_idx": None, "source_sec": None},
                {"text": "重點二", "source_idx": None, "source_sec": None}]
    assert m["summary"]["key_points"] == expected
    assert _raw_key_points(mid) == expected          # 資料庫存的就是物件形狀


def test_acceptance_4_legacy_string_key_points_are_converted(client):
    """§5.1 驗收 4：舊資料的字串 key_points 經 API 回傳為 {text, source_idx: null, source_sec: null}。"""
    mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 你好"}).json()["id"]
    _wait(client, mid)
    conn = sqlite3.connect(config.db_path())
    with conn:
        conn.execute("UPDATE summaries SET key_points=? WHERE meeting_id=?", ('["舊重點一", "舊重點二"]', mid))
    conn.close()
    kp = client.get(f"/api/meetings/{mid}").json()["summary"]["key_points"]
    assert kp == [{"text": "舊重點一", "source_idx": None, "source_sec": None},
                  {"text": "舊重點二", "source_idx": None, "source_sec": None}]
    md = client.get(f"/api/meetings/{mid}/export.md").text
    assert "- 舊重點一\n- 舊重點二\n" in md and "來源未確認" not in md.split("## 待辦事項")[0]


def test_save_summary_keeps_sources_of_object_key_points(client):
    mid = client.post("/api/meetings", data={"transcript_text": "[00:01] 你好\n[00:12] 再見"}).json()["id"]
    _wait(client, mid)
    db.save_summary(mid, "o", [{"text": "有來源", "source_idx": 1, "source_sec": 12.0}, "沒來源"], [], [])
    kp = client.get(f"/api/meetings/{mid}").json()["summary"]["key_points"]
    assert kp == [{"text": "有來源", "source_idx": 1, "source_sec": 12.0},
                  {"text": "沒來源", "source_idx": None, "source_sec": None}]


# ---------- 匯出 ----------

def _md(key_points, has_ts=True):
    meeting = {"title": "t", "meeting_date": "2026-11-20", "participants": [], "has_timestamps": has_ts}
    result = {"summary": {"overview": "o", "key_points": key_points}, "action_items": [], "decisions": [], "transcript": []}
    return export.build_markdown(meeting, result)


def test_markdown_key_points_with_and_without_source():
    md = _md([{"text": "甲", "source_idx": 2, "source_sec": 75.0}, {"text": "乙", "source_idx": None, "source_sec": None}])
    assert "- 甲（01:15）\n- 乙\n" in md
    md = _md([{"text": "甲", "source_idx": 2, "source_sec": 0.0}], has_ts=False)
    assert "- 甲（#3）\n" in md                      # 沒有時間戳記：句編號從 1 起算


def test_markdown_still_accepts_legacy_strings():
    assert "- 舊\n" in _md(["舊"])
