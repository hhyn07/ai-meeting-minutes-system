"""S0-A PR 4：擴充點（K2）、外掛載入、匯出模型、相似度、零修改擴充（§5.1 驗收 2）、
契約測試 test_contract_hooks_isolated（§10.2）。"""
import hashlib
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db, hooks, main, migrations, plugins, routes  # noqa: E402
from app.schemas import LLMOutput  # noqa: E402
from app.services import export, gemini, llm, postprocess, prompt, similarity  # noqa: E402

from helpers import good_output  # noqa: E402

APP_DIR = Path(main.__file__).parent
SEG_TEXT = "[00:01] 小明：你好\n[00:05] 小華：再見"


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
    return TestClient(main.app)


def _wait(client, mid, states=("done", "failed", "transcribed")):
    for _ in range(100):
        m = client.get(f"/api/meetings/{mid}").json()
        if m.get("status") in states:
            return m
        time.sleep(0.05)
    return m


def _done_meeting(client):
    mid = client.post("/api/meetings", data={"transcript_text": SEG_TEXT}).json()["id"]
    assert _wait(client, mid)["status"] == "done"
    return mid


def _boom(*args):
    raise RuntimeError("故意失敗")


# ---------- similarity ----------

@pytest.mark.parametrize("a,b,expected", [
    ("做事", "做事", 1.0),
    ("做 事！", "做事", 1.0),                 # 去空白與標點
    ("ＡＢＣ，", "abc", 1.0),                 # 全形轉半形、大小寫
    ("", "", 1.0),
    ("", "做事", 0.0),
])
def test_similar_exact_cases(a, b, expected):
    assert similarity.similar(a, b) == expected


def test_similar_partial_and_unrelated():
    assert 0.5 < similarity.similar("小明下週五交報告", "小明週五前交報告") < 1.0
    assert similarity.similar("確認預算", "訂便當") < 0.3


# ---------- add_meeting_view ----------

def test_meeting_view_adds_field_without_leaking_db_columns(client):
    hooks.add_meeting_view(lambda m: m.update(zz_ratio=0.25))
    m = client.get(f"/api/meetings/{_done_meeting(client)}").json()
    assert m["zz_ratio"] == 0.25
    # template 自 S0-A PR 5a 起是 MeetingOut 宣告的欄位（K1，可設定），所以不在這份清單裡
    # is_demo 自 S0 審查修正起也是 MeetingOut 宣告的欄位（K1：列表與結果頁要顯示示範徽章）
    for col in ("owner_id", "series_id", "transcript_edited_at", "audio_path"):
        assert col not in m, f"資料庫欄位 {col} 不應出現在回應"


def test_failing_meeting_view_is_skipped_and_partial_fields_removed(client):
    def half(m):
        m["zz_half"] = 1
        raise RuntimeError("x")
    hooks.add_meeting_view(half)
    r = client.get(f"/api/meetings/{_done_meeting(client)}")
    assert r.status_code == 200 and "zz_half" not in r.json()


# ---------- add_meeting_deleted ----------

def test_meeting_deleted_called_and_failure_isolated(client):
    called = []
    hooks.add_meeting_deleted(called.append)
    hooks.add_meeting_deleted(_boom)
    mid = _done_meeting(client)
    assert client.delete(f"/api/meetings/{mid}").status_code == 204
    assert called == [mid]


# ---------- add_postprocessor ----------

def _ctx(segments=None):
    segs = segments if segments is not None else [{"idx": 0, "start_sec": 1.0}, {"idx": 1, "start_sec": 5.0}]
    return hooks.Ctx(meeting={"template": "general"}, segments=segs)


def test_postprocessors_run_in_order_and_failures_are_skipped():
    # 序號 200、300 已由 M01 登記（plugins/validation.py），這裡改用 210、310（M01 之後的 PR）
    seen = []
    hooks.add_postprocessor(lambda out, ctx: seen.append(310) or out, 310)
    hooks.add_postprocessor(_boom, 250)
    hooks.add_postprocessor(lambda out, ctx: seen.append(210) or out.model_copy(update={"overview": "改過"}), 210)
    out = hooks.run_postprocessors(good_output(), _ctx())
    assert seen == [210, 310] and out.overview == "改過"


def test_postprocessor_order_conflict_rejected_but_same_fn_is_idempotent():
    fn = lambda out, ctx: out  # noqa: E731
    hooks.add_postprocessor(fn, 900)
    hooks.add_postprocessor(fn, 900)
    with pytest.raises(ValueError):
        hooks.add_postprocessor(lambda out, ctx: out, 900)


def test_baseline_postprocessor_100_clears_unknown_source_idx():
    out = good_output(action_items=[{"owner": "a", "task": "t", "due": None, "source_idx": 99}],
                      decisions=[{"content": "d", "source_idx": 1}])
    fixed = postprocess.validate_sources(out, _ctx())
    assert fixed.action_items[0].source_idx is None and fixed.decisions[0].source_idx == 1


# ---------- add_prompt_rule、register_template ----------

def _capture_prompt(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(llm, "_call_gemini", lambda p: sent.append(p) or good_output().model_dump_json())
    monkeypatch.setattr(gemini, "call_with_backoff", lambda fn: fn())
    return sent


def test_no_rules_means_prompt_identical_to_v03(monkeypatch):
    # 只留基線規則（general 模板沒有指示）。模組登記的規則（例：M02 的待確認事項規則）不屬於這個測試的範圍，
    # 它們各自的測試在 test_open_questions.py；isolated_hooks 會在測試結束後還原登記。
    hooks._state["prompt_rules"].clear()
    hooks.add_prompt_rule(prompt.template_rule)
    sent = _capture_prompt(monkeypatch)
    segs = [{"idx": 0, "start_sec": 1.0, "speaker": None, "text": "你好"}]
    postprocess.summarize_single(segs, hooks.Ctx(meeting={"template": "general"}, segments=segs,
                                                 participants=["小明"]))
    assert sent == ["參與者名單：小明\n\n以下是會議逐字稿：\n\n[#0 00:01] 你好"]


def test_prompt_rules_and_template_instruction_reach_prompt(monkeypatch):
    sent = _capture_prompt(monkeypatch)
    hooks.register_template("weekly", "週會", "", "重點依本週進度整理")
    hooks.add_prompt_rule(lambda ctx: "會議日期是 2026-11-20")
    hooks.add_prompt_rule(_boom)                                 # 出錯的規則被略過
    segs = [{"idx": 0, "start_sec": 1.0, "speaker": None, "text": "你好"}]
    postprocess.summarize_single(segs, hooks.Ctx(meeting={"template": "weekly"}, segments=segs))
    assert "- 重點依本週進度整理\n" in sent[0] and "- 會議日期是 2026-11-20\n" in sent[0]
    assert sent[0].index("補充規則") < sent[0].index("以下是會議逐字稿")


# ---------- register_summarize_strategy ----------

def test_strategy_with_true_when_is_chosen_otherwise_single():
    hooks.register_summarize_strategy("long", lambda s, c: "LONG", when=lambda ctx: len(ctx.segments) > 1)
    assert hooks.choose_strategy(_ctx()).name == "long"
    assert hooks.choose_strategy(_ctx([{"idx": 0, "start_sec": 0}])).name == "single"
    hooks.register_summarize_strategy("broken", lambda s, c: "X", when=_boom)
    assert hooks.choose_strategy(_ctx([{"idx": 0, "start_sec": 0}])).name == "single"


# ---------- register_exporter ----------

def test_registered_exporter_served_by_generic_endpoint(client):
    hooks.register_exporter("zzt", "text/plain; charset=utf-8",
                            lambda model, opts: f"{model.meeting['title']}|{len(model.transcript)}".encode())
    mid = _done_meeting(client)
    r = client.get(f"/api/meetings/{mid}/export.zzt")
    assert r.status_code == 200 and r.text.endswith("|2") and r.headers["content-type"].startswith("text/plain")
    assert ".zzt" in r.headers["content-disposition"]
    assert client.get(f"/api/meetings/{mid}/export.nope").json()["error"]["code"] == "NOT_FOUND"


def test_export_md_unchanged_through_registry(client):
    mid = _done_meeting(client)
    r = client.get(f"/api/meetings/{mid}/export.md")
    expected = export.build_markdown(db.get_meeting(mid), db.get_result(mid))
    assert r.status_code == 200 and r.text == expected
    assert client.get(f"/api/meetings/{mid}/export.MD").text == expected      # 通用端點也可以


def test_export_requires_done(client):
    mid = client.post("/api/meetings", data={"transcript_text": SEG_TEXT, "summarize": "false"}).json()["id"]
    _wait(client, mid)
    assert client.get(f"/api/meetings/{mid}/export.md").status_code == 409


# ---------- register_meeting_filter ----------

def test_meeting_filter_param_and_failure_isolation(client):
    for title in ("甲", "乙"):
        client.post("/api/meetings", data={"transcript_text": SEG_TEXT, "title": title, "summarize": "false"})
    hooks.register_meeting_filter("zz_title", lambda v: ("m.title = ?", [v]))
    r = client.get("/api/meetings", params={"zz_title": "甲"}).json()
    assert r["total"] == 1 and r["items"][0]["title"] == "甲"
    hooks.register_meeting_filter("zz_bad", _boom)
    assert client.get("/api/meetings", params={"zz_bad": "x"}).json()["total"] == 2


# ---------- §10.2 test_contract_hooks_isolated ----------

def test_contract_hooks_isolated(client):
    """所有「可隔離」擴充點都登記一個會出錯的函式，主流程（建立→摘要→讀取→匯出→刪除）仍正常。"""
    hooks.add_meeting_view(_boom)
    hooks.add_meeting_deleted(_boom)
    hooks.add_postprocessor(_boom, 999)
    hooks.add_prompt_rule(_boom)
    hooks.register_meeting_filter("zz", _boom)
    mid = _done_meeting(client)
    assert client.get(f"/api/meetings/{mid}").status_code == 200
    assert client.get("/api/meetings", params={"zz": "1"}).status_code == 200
    assert client.get(f"/api/meetings/{mid}/export.md").status_code == 200
    assert client.delete(f"/api/meetings/{mid}").status_code == 204


def test_hook_errors_logged_without_content(client, caplog):
    secret = "機密逐字稿內容"

    def leak(out, ctx):
        raise RuntimeError(secret)
    hooks.add_postprocessor(leak, 999)
    with caplog.at_level("WARNING", logger="app.hooks"):
        _done_meeting(client)
    assert "RuntimeError" in caplog.text and secret not in caplog.text


# ---------- 外掛載入 ----------

def _write(dirpath: Path, name: str, code: str) -> None:
    dirpath.mkdir(parents=True, exist_ok=True)
    (dirpath / f"{name}.py").write_text(code, encoding="utf-8")


@pytest.fixture()
def extra_dirs(tmp_path):
    """把暫存目錄加進 routes／plugins／migrations 套件的搜尋路徑（測試結束後移除）。"""
    dirs = {"routes": tmp_path / "x_routes", "plugins": tmp_path / "x_plugins", "migrations": tmp_path / "x_migrations"}
    pkgs = {"routes": routes, "plugins": plugins, "migrations": migrations}
    for k, d in dirs.items():
        d.mkdir()
        pkgs[k].__path__.append(str(d))
    yield dirs
    for k, d in dirs.items():
        pkgs[k].__path__.remove(str(d))
    for name in [n for n in sys.modules if n.split(".")[-1].startswith("zz_")]:
        del sys.modules[name]


def test_broken_plugin_is_skipped(extra_dirs):
    _write(extra_dirs["plugins"], "zz_broken", "raise ImportError('壞掉的外掛')\n")
    _write(extra_dirs["plugins"], "zz_ok", "from app import hooks\nhooks.add_prompt_rule(lambda ctx: 'ok')\n")
    loaded = main.load_plugins()
    assert "zz_ok" in loaded and "zz_broken" not in loaded


def _hash_app_files() -> dict[str, str]:
    return {str(p.relative_to(APP_DIR)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(APP_DIR.rglob("*.py"))}


def test_zero_modification_extension(extra_dirs, tmp_path, monkeypatch):
    """§5.1 驗收 2：只「新增」一個範例模組（route＋plugin＋migration），重新建立應用後三者都生效，
    而且 app/ 底下任何既有檔案都沒有被修改。"""
    before = _hash_app_files()
    _write(extra_dirs["routes"], "zz_example",
           "from fastapi import APIRouter\nrouter = APIRouter(prefix='/api')\n"
           "@router.get('/zz-example')\ndef zz():\n    return {'ok': True}\n")
    _write(extra_dirs["plugins"], "zz_example",
           "from app import hooks\nhooks.add_meeting_view(lambda m: m.update(zz_example=True))\n")
    _write(extra_dirs["migrations"], "20991231_zz_example",
           "def up(c):\n    c.execute('CREATE TABLE zz_example (id INTEGER PRIMARY KEY)')\n")

    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(llm, "summarize", lambda text, participants=None, **kw: good_output())
    app = main.create_app()
    db.init_db()
    client = TestClient(app)

    assert client.get("/api/zz-example").json() == {"ok": True}                       # route
    assert _wait(client, _done_meeting(client)).get("zz_example") is True             # plugin
    with db.connect() as c:                                                            # migration
        assert c.execute("SELECT name FROM sqlite_master WHERE name='zz_example'").fetchone()
        assert c.execute("SELECT 1 FROM schema_migrations WHERE name='20991231_zz_example'").fetchone()
    assert _hash_app_files() == before, "不得修改 app/ 底下任何既有檔案"


def test_llm_output_type_is_preserved_through_chain(client):
    """後處理鏈與策略不改變型別：存進資料庫的仍是 LLMOutput 的內容。"""
    out = hooks.run_postprocessors(good_output(), _ctx())
    assert isinstance(out, LLMOutput)


# ---------- S0A-010：meeting_view 唯讀 ----------

def test_meeting_view_cannot_modify_or_delete_existing_fields(client):
    """重新指定或刪除既有欄位 → 還原、它新增的欄位也移除；其他擴充函式不受影響。"""
    def rude(m):
        m["title"] = "被改掉的標題"
        m["zz_rude"] = 1
    def deleter(m):
        del m["summary"]
    hooks.add_meeting_view(rude)
    hooks.add_meeting_view(deleter)
    hooks.add_meeting_view(lambda m: m.update(zz_ok=True))
    mid = _done_meeting(client)
    m = client.get(f"/api/meetings/{mid}").json()
    assert m["title"].startswith("逐字稿") and "zz_rude" not in m
    assert m["summary"] is not None and m["zz_ok"] is True


def test_meeting_view_rejection_is_logged_without_content(client, caplog):
    hooks.add_meeting_view(lambda m: m.update(title="x"))
    with caplog.at_level("WARNING", logger="app.hooks"):
        client.get(f"/api/meetings/{_done_meeting(client)}")
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "修改了既有欄位" in text and "title" in text and "你好" not in text
