"""M03：services/rangefile.py（單一 Range 串流）。只需要 starlette＋httpx，不需要 FastAPI 或 ffmpeg。"""
import gc
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("starlette")
try:                                  # 新版 starlette 的 TestClient 也接受 httpx2
    import httpx  # noqa: F401
except ImportError:
    pytest.importorskip("httpx2")

from starlette.applications import Starlette  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.routing import Route  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from app.services import rangefile  # noqa: E402
from app.services.rangefile import RangeNotSatisfiable, media_type_for, parse_range, serve_file  # noqa: E402

DATA = bytes(range(256)) * 1000      # 256,000 位元組，內容可由位置推算（byte i == i % 256），大於 CHUNK_SIZE


@pytest.fixture()
def f(tmp_path):
    p = tmp_path / "a.mp3"
    p.write_bytes(DATA)
    return p


def app_for(path, **kw):
    """把 serve_file 掛成一個最小的 Starlette 應用，用真正的 HTTP 請求檢查回應。"""
    async def endpoint(request: Request):
        return serve_file(path, range_header=request.headers.get("range"), if_range=request.headers.get("if-range"),
                          head=request.method == "HEAD", **kw)
    return TestClient(Starlette(routes=[Route("/f", endpoint, methods=["GET", "HEAD"])]))


# ---------- parse_range ----------

@pytest.mark.parametrize("header,size,expected", [
    (None, 100, None),
    ("", 100, None),
    ("bytes=0-9", 100, (0, 9)),
    ("bytes=10-", 100, (10, 99)),
    ("bytes=-10", 100, (90, 99)),
    ("bytes=0-0", 100, (0, 0)),                 # 單一位元組
    ("bytes=99-99", 100, (99, 99)),             # 最後一個位元組
    ("bytes=50-5000", 100, (50, 99)),           # 終點超出檔尾：截到檔尾
    ("bytes=-5000", 100, (0, 99)),              # 後 n 個大於檔案：整份（仍是 206）
    ("BYTES=1-2", 100, (1, 2)),                 # 單位不分大小寫
    (" bytes = 1-2 ", 100, (1, 2)),             # 空白容忍
    ("items=0-9", 100, None),                   # 不是 bytes：忽略
    ("garbage", 100, None),                     # 沒有 "="：忽略
    ("bytes=0-4,10-14", 100, None),             # multi-range：忽略（回整份）
])
def test_parse_range_ok(header, size, expected):
    assert parse_range(header, size) == expected


@pytest.mark.parametrize("header,size", [
    ("bytes=100-", 100),          # 起點等於大小
    ("bytes=100-200", 100),
    ("bytes=5000-", 100),
    ("bytes=-0", 100),            # 後 0 個位元組
    ("bytes=5-2", 100),           # 起點大於終點
    ("bytes=-", 100),
    ("bytes=", 100),
    ("bytes=abc", 100),
    ("bytes=a-b", 100),
    ("bytes=1-2-3", 100),
    ("bytes=-5-", 100),
    ("bytes=٣-٥", 100),          # 全形／其他字集的數字不算數字
    ("bytes=" + "9" * 19 + "-", 100),     # 超長數字
    ("bytes=0-9", 0),             # 空檔案沒有任何可滿足的範圍
    ("bytes=-5", 0),
])
def test_parse_range_unsatisfiable(header, size):
    with pytest.raises(RangeNotSatisfiable) as e:
        parse_range(header, size)
    assert e.value.size == size


# ---------- 經由 HTTP ----------

def test_full_file_200(f):
    r = app_for(f).get("/f")
    assert r.status_code == 200 and r.content == DATA
    assert r.headers["accept-ranges"] == "bytes" and r.headers["content-length"] == str(len(DATA))
    assert r.headers["content-type"] == "audio/mpeg" and "content-range" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "private, no-cache"


@pytest.mark.parametrize("header,start,end", [
    ("bytes=0-99", 0, 99),
    ("bytes=1000-1999", 1000, 1999),
    ("bytes=65530-65545", 65530, 65545),                # 跨過 64 KB 區塊邊界
    ("bytes=200000-", 200000, len(DATA) - 1),
    ("bytes=-500", len(DATA) - 500, len(DATA) - 1),
    ("bytes=255999-255999", len(DATA) - 1, len(DATA) - 1),
    ("bytes=0-99999999", 0, len(DATA) - 1),
])
def test_range_206_returns_exact_bytes(f, header, start, end):
    r = app_for(f).get("/f", headers={"Range": header})
    assert r.status_code == 206
    assert r.content == DATA[start:end + 1]
    assert r.headers["content-range"] == f"bytes {start}-{end}/{len(DATA)}"
    assert r.headers["content-length"] == str(end - start + 1)
    assert r.headers["accept-ranges"] == "bytes"


@pytest.mark.parametrize("header", ["bytes=256000-", "bytes=999999-", "bytes=-0", "bytes=9-3", "bytes=oops"])
def test_unsatisfiable_416_with_content_range_and_k10_error(f, header):
    r = app_for(f).get("/f", headers={"Range": header})
    assert r.status_code == 416
    assert r.headers["content-range"] == f"bytes */{len(DATA)}"
    assert r.json() == {"error": {"code": "RANGE_NOT_SATISFIABLE", "message": "要求的播放範圍超出音檔大小"}}


def test_multi_range_and_other_units_fall_back_to_200(f):
    for h in ("bytes=0-1,5-6", "items=0-9"):
        r = app_for(f).get("/f", headers={"Range": h})
        assert r.status_code == 200 and r.content == DATA and "content-range" not in r.headers


def test_if_range_matching_etag_keeps_range_and_mismatch_returns_full(f):
    c = app_for(f)
    etag = c.get("/f").headers["etag"]
    last_modified = c.get("/f").headers["last-modified"]
    ok = c.get("/f", headers={"Range": "bytes=0-9", "If-Range": etag})
    assert ok.status_code == 206 and ok.content == DATA[:10]
    ok = c.get("/f", headers={"Range": "bytes=0-9", "If-Range": last_modified})
    assert ok.status_code == 206
    stale = c.get("/f", headers={"Range": "bytes=0-9", "If-Range": '"old-etag"'})
    assert stale.status_code == 200 and stale.content == DATA
    weak = c.get("/f", headers={"Range": "bytes=0-9", "If-Range": "W/" + etag})
    assert weak.status_code == 200
    # 檔案內容改變（大小與修改時間不同）後，舊 ETag 失效
    f.write_bytes(DATA + b"x")
    os.utime(f, (1_700_000_000, 1_700_000_000))
    assert c.get("/f", headers={"Range": "bytes=0-9", "If-Range": etag}).status_code == 200


def test_head_has_same_headers_and_no_body(f):
    c = app_for(f)
    r = c.head("/f", headers={"Range": "bytes=10-19"})
    assert r.status_code == 206 and r.content == b""
    assert r.headers["content-range"] == f"bytes 10-19/{len(DATA)}" and r.headers["content-length"] == "10"
    assert c.head("/f").headers["content-length"] == str(len(DATA))


def test_explicit_media_type_overrides_extension(f):
    assert app_for(f, media_type="audio/x-test").get("/f").headers["content-type"] == "audio/x-test"


def test_empty_file(tmp_path):
    p = tmp_path / "e.wav"
    p.write_bytes(b"")
    c = app_for(p)
    assert c.get("/f").status_code == 200 and c.get("/f").content == b""
    assert c.get("/f", headers={"Range": "bytes=0-"}).status_code == 416


def test_missing_file_raises_for_caller_to_map_to_404(tmp_path):
    with pytest.raises(FileNotFoundError):
        serve_file(tmp_path / "nope.mp3")


def test_file_handle_is_closed_after_every_kind_of_response(f):
    """不論 200／206／416／HEAD，檔案控制代碼都要被關閉（長時間執行不會漏）。"""
    def open_fds():
        gc.collect()
        return len(os.listdir("/proc/self/fd")) if os.path.isdir("/proc/self/fd") else None

    c = app_for(f)
    before = open_fds()
    for h in (None, "bytes=0-9", "bytes=999999-", "bytes=-5"):
        c.get("/f", headers={"Range": h} if h else {})
    c.head("/f")
    after = open_fds()
    if before is not None:
        assert after <= before


def test_audio_deleted_mid_stream_still_completes(f):
    """串流途中檔案被刪除：握著的檔案控制代碼讓這次請求完整送完（POSIX）。"""
    resp = serve_file(f)
    f.unlink()
    chunks = []

    async def consume():
        async for ch in resp.body_iterator:
            chunks.append(ch)
            if len(chunks) == 1:
                assert not f.exists()
    import asyncio
    asyncio.run(consume())
    assert b"".join(chunks) == DATA


@pytest.mark.parametrize("name,expected", [
    ("a.mp3", "audio/mpeg"), ("a.WAV", "audio/wav"), ("a.m4a", "audio/mp4"), ("a.mp4", "audio/mp4"),
    ("a.webm", "audio/webm"), ("a.ogg", "audio/ogg"), ("a.flac", "audio/flac"),
    ("a.xyz", "application/octet-stream"), ("noext", "application/octet-stream"),
])
def test_media_type_for(name, expected):
    assert media_type_for(name) == expected


def test_media_types_cover_every_uploadable_audio_extension():
    """上傳接受的副檔名（config.ALLOWED_EXTENSIONS）都要有對應的 audio/* 類型，否則瀏覽器可能不肯播。"""
    from app import config
    for ext in config.ALLOWED_EXTENSIONS:
        assert media_type_for("x" + ext).startswith("audio/"), ext
    assert rangefile.CHUNK_SIZE == 64 * 1024
