"""BL-001：貼上逐字稿 1～2 MB 時，不得被框架的 1 MB 表單欄位上限擋成 400。

規格（v1.0 §P1-1）：逐字稿上限 2 MB（MAX_TRANSCRIPT_KB），超過回 413 FILE_TOO_LARGE。
前端以 multipart（FormData）送出；API 也可能被以 urlencoded 呼叫，兩種都要測。
"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, db  # noqa: E402
from app.main import app  # noqa: E402
from app.routes import meetings_core  # noqa: E402

LIMIT = config.MAX_TRANSCRIPT_KB * 1024


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    return TestClient(app)


def _text(n_bytes: int, char: str = "x") -> str:
    """產生 UTF-8 長度約為 n_bytes、每 50 字換行的逐字稿（每行是一句）。"""
    per_char = len(char.encode("utf-8"))
    line = char * 50 + "\n"
    body = line * (n_bytes // len(line.encode("utf-8")))
    return body + char * ((n_bytes - len(body.encode("utf-8"))) // per_char)


def _multipart(client, text):
    # files=(None, 值) 讓 httpx 以 multipart 送出一般欄位（與前端 FormData 相同）
    return client.post("/api/meetings", files={"transcript_text": (None, text), "summarize": (None, "false")})


def test_multipart_1_5mb_ascii_transcript_is_accepted(client):
    r = _multipart(client, _text(1536 * 1024))
    assert r.status_code == 201, r.text


def test_multipart_just_under_limit_chinese_transcript_is_accepted(client):
    r = _multipart(client, _text(LIMIT - 300, "會"))
    assert r.status_code == 201, r.text


def test_urlencoded_chinese_transcript_over_1mb_encoded_is_accepted(client):
    """700 KB 的中文 urlencoded 後約 2.1 MB（每個位元組變成 %XX）；修正前會被擋成 400。"""
    r = client.post("/api/meetings", data={"transcript_text": _text(700 * 1024, "會"), "summarize": "false"})
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("sender", ["multipart", "urlencoded"])
def test_over_limit_returns_413_in_project_format(client, sender):
    text = "x" * (LIMIT + 1)
    if sender == "multipart":
        r = _multipart(client, text)
    else:
        r = client.post("/api/meetings", data={"transcript_text": text})
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_field_limit_covers_worst_case_urlencoding():
    """欄位上限必須 ≥ 上限的 3 倍（每個位元組最多編成 3 個位元組），否則中文逐字稿仍會被擋。"""
    assert meetings_core.TRANSCRIPT_FIELD_LIMIT >= 3 * LIMIT
