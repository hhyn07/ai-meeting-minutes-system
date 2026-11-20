"""M01 語意驗證（規格書 v1.1 §5.3 驗收 1～3）。"""
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db, hooks, main  # noqa: E402
from app.schemas import UNASSIGNED, LLMActionItem, LLMDecision  # noqa: E402
from app.services import llm, validators  # noqa: E402

from helpers import good_output  # noqa: E402

SEGS = [
    {"idx": 0, "start_sec": 0, "speaker": "小明", "text": "大家好，今天討論期末專題。"},
    {"idx": 1, "start_sec": 5, "speaker": "小華", "text": "報告請在下禮拜五前交，阿強負責投影片。"},
    {"idx": 2, "start_sec": 9, "speaker": None, "text": "預算在十一月二十號前確認，月底要結案。"},
]


# ---------- 正規化 ----------

@pytest.mark.parametrize("raw,expected", [
    ("下禮拜五", "下週5"), ("星期日", "週7"), ("這週", "本週"), ("這個月底", "本月底"),
    ("十一月二十號", "11月20日"), ("２０２６／１１／２０", "2026年11月20日"), ("三十一日", "31日"),
    ("11/20", "11月20日"), ("11-05", "11月5日"), ("1.5", "1月5日"),
])
def test_normalize(raw, expected):
    assert validators.normalize(raw) == expected


# ---------- 負責人（驗收 1） ----------

@pytest.mark.parametrize("owner,participants,expected", [
    ("小明", ["小明", "小華"], "小明"),           # 在名單
    ("阿強", ["小明"], "阿強"),                   # 不在名單，但逐字稿有提到
    ("小華", [], "小華"),                         # 名單空：只看逐字稿（說話者）
    ("老王", ["小明"], UNASSIGNED),               # 名單沒有、逐字稿也沒有
    ("老王", [], UNASSIGNED),
    (UNASSIGNED, ["小明"], UNASSIGNED),
])
def test_check_owner(owner, participants, expected):
    assert validators.check_owner(owner, participants, SEGS) == expected


# ---------- 期限（驗收 1） ----------

@pytest.mark.parametrize("due,expected_kept", [
    ("下週五", True),          # 逐字稿說「下禮拜五」→ 正規化後相同 → 保留
    ("11/20", True),           # 逐字稿是「十一月二十號」→ 兩邊都正規化成 11月20日
    ("2026/11/20", True),      # 年份不比對（逐字稿口語很少講年份）
    ("11/21", False),
    ("11月20日", True),
    ("月底", True),
    ("明天", False),           # 逐字稿沒有
    ("下週三", False),
    ("下週五、月底", True),     # 多個關鍵詞全部找得到
    ("下週五、明天", False),    # 任一找不到就清除
    ("盡快", False),           # 抽不出關鍵詞，且整段文字不在逐字稿
    (None, None),
])
def test_check_due(due, expected_kept):
    result = validators.check_due(due, SEGS)
    if expected_kept is None:
        assert result is None
    else:
        assert (result == due) is expected_kept


# ---------- 去重（驗收 2：邊界） ----------

def _a(task, idx):
    return LLMActionItem(owner="小明", task=task, due=None, source_idx=idx)


def test_dedup_merges_when_gap_2_and_similar():
    out = validators.dedup([_a("交期末報告", 5), _a("交期末報告。", 3)], lambda a: a.task)
    assert len(out) == 1 and out[0].source_idx == 3          # 保留來源較早者


def test_dedup_keeps_both_when_gap_3():
    assert len(validators.dedup([_a("交期末報告", 5), _a("交期末報告", 2)], lambda a: a.task)) == 2


def test_dedup_threshold_boundary(monkeypatch):
    a, b = _a("甲乙丙丁戊", 1), _a("甲乙丙丁己", 1)
    score = validators.similar(a.task, b.task)                # 0.8
    assert len(validators.dedup([a, b], lambda x: x.task, threshold=score)) == 1          # 剛好等於門檻：合併
    assert len(validators.dedup([a, b], lambda x: x.task, threshold=score + 0.01)) == 2   # 低於門檻：不合併


def test_dedup_missing_source_skips_gap_condition_and_prefers_item_with_source():
    out = validators.dedup([_a("交期末報告", None), _a("交期末報告", 40)], lambda a: a.task)
    assert len(out) == 1 and out[0].source_idx == 40


def test_dedup_decisions():
    ds = [LLMDecision(content="採用方案A", source_idx=1), LLMDecision(content="採用方案 A", source_idx=2),
          LLMDecision(content="下週再開會", source_idx=2)]
    assert [d.content for d in validators.dedup(ds, lambda d: d.content)] == ["採用方案A", "下週再開會"]


# ---------- 未確認比例（驗收 3） ----------

def test_unverified_ratio_ignores_manual_items():
    acts = [{"source_idx": None}, {"source_idx": 1}, {"source_idx": None, "origin": "manual"}]
    assert validators.unverified_ratio(acts, [{"source_idx": None}]) == pytest.approx(2 / 3)
    assert validators.unverified_ratio([], []) == 0.0


# ---------- 整合：外掛已登記並在摘要流程中生效 ----------

def test_plugin_registered_at_reserved_orders():
    from app.plugins import validation
    state = hooks.snapshot()["postprocessors"]
    assert state[200] is validation.owner_and_due and state[300] is validation.dedup_items


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    db.init_db()
    return TestClient(main.app)


def _run(client, monkeypatch, output, participants=""):
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: output)
    text = "\n".join(f"[00:0{s['start_sec']}] {s['speaker'] + '：' if s['speaker'] else ''}{s['text']}" for s in SEGS)
    mid = client.post("/api/meetings", data={"transcript_text": text, "participants": participants}).json()["id"]
    for _ in range(100):
        m = client.get(f"/api/meetings/{mid}").json()
        if m["status"] in ("done", "failed"):
            return m
        time.sleep(0.05)
    return m


def test_end_to_end_owner_due_and_dedup(client, monkeypatch):
    out = good_output(action_items=[
        {"owner": "老王", "task": "交報告", "due": "下週五", "source_idx": 1},
        {"owner": "阿強", "task": "做投影片", "due": "明天", "source_idx": 1},
        {"owner": "阿強", "task": "做投影片。", "due": None, "source_idx": 2},
    ], decisions=[{"content": "月底結案", "source_idx": 99}])
    m = _run(client, monkeypatch, out, participants="小明, 小華")
    acts = m["action_items"]
    assert [(a["owner"], a["task"], a["due"]) for a in acts] == [("未指定", "交報告", "下週五"),
                                                                 ("阿強", "做投影片", None)]
    assert m["unverified_ratio"] == pytest.approx(1 / 3, abs=1e-3)       # 決議的來源 99 不存在


def test_banner_ratio_above_half(client, monkeypatch):
    out = good_output(action_items=[{"owner": "小明", "task": "甲", "due": None, "source_idx": 99},
                                    {"owner": "小明", "task": "乙乙乙", "due": None, "source_idx": 98}],
                      decisions=[{"content": "丙", "source_idx": 0}])
    assert _run(client, monkeypatch, out)["unverified_ratio"] > validators.UNVERIFIED_WARN_RATIO
