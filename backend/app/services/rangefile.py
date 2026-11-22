"""單一 HTTP Range 的檔案串流（RFC 9110 §14）。M03 的音檔路由使用；M18 分享音檔時共用同一個函式。

只依賴 starlette（不依賴 FastAPI 與 app 內其他模組），所以可以單獨測試。

行為（規格書 §5.5）：
| 請求 | 回應 |
|---|---|
| 沒有 Range、或 Range 的單位不是 bytes、或同時要求多段（multi-range） | 200＋完整檔案（RFC 允許忽略 Range；多段不支援） |
| bytes=a-b／bytes=a-／bytes=-n，且範圍有一部分在檔案內 | 206＋Content-Range（結尾超出檔案時截到檔尾；-n 大於檔案時回整份） |
| 起點 ≥ 檔案大小、bytes=-0、起點 > 終點、或 bytes= 後面不是合法的單一範圍 | 416＋Content-Range: bytes */<大小>（K10 錯誤格式，code＝RANGE_NOT_SATISFIABLE） |
| If-Range 與目前檔案的 ETag／Last-Modified 不符 | 忽略 Range，回 200＋完整檔案 |
| HEAD | 同 GET 的狀態與標頭，沒有內容 |

檔案在請求開始時就開啟並一直握著：即使串流到一半音檔被刪除（Linux），這次請求仍會完整送完；
還沒開啟前就不存在則丟出 FileNotFoundError，由呼叫端轉成 404。
"""
import os
import re
from email.utils import formatdate
from pathlib import Path
from typing import BinaryIO, Iterator

from starlette.responses import JSONResponse, Response, StreamingResponse

CHUNK_SIZE = 64 * 1024

# 瀏覽器 <audio> 能辨識的類型；沒列到的副檔名用 application/octet-stream（不猜測內容，避免 MIME 嗅探）
MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".aac": "audio/aac",
}

# 單一範圍的語法：bytes=起-終、bytes=起-、bytes=-後 n 個位元組。數字最多 18 位（避免超長數字字串）。
_SPEC = re.compile(r"([0-9]{1,18})?-([0-9]{1,18})?")


class RangeNotSatisfiable(Exception):
    """範圍無法滿足（416）。size 是目前檔案大小，用於 Content-Range: bytes */size。"""

    def __init__(self, size: int):
        super().__init__("range not satisfiable")
        self.size = size


def media_type_for(path: str | Path) -> str:
    return MEDIA_TYPES.get(Path(path).suffix.lower(), "application/octet-stream")


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """解析 Range 標頭，回傳 (起點, 終點)（含終點，已截到檔案內）。

    回傳 None＝不使用 Range（沒有標頭、單位不是 bytes、多段）；範圍無法滿足丟 RangeNotSatisfiable。
    """
    if not header:
        return None
    unit, sep, spec = header.partition("=")
    if not sep or unit.strip().lower() != "bytes":
        return None
    spec = spec.strip()
    if "," in spec:                      # multi-range：不支援，依 RFC 忽略 Range、回整份
        return None
    m = _SPEC.fullmatch(spec)
    if m is None or (m[1] is None and m[2] is None) or size <= 0:
        raise RangeNotSatisfiable(size)
    first, last = m[1], m[2]
    if first is None:                    # bytes=-n：最後 n 個位元組
        n = int(last)
        if n == 0:
            raise RangeNotSatisfiable(size)
        return max(0, size - n), size - 1
    start = int(first)
    if start >= size:
        raise RangeNotSatisfiable(size)
    if last is None:
        return start, size - 1
    end = int(last)
    if end < start:
        raise RangeNotSatisfiable(size)
    return start, min(end, size - 1)


def error_response(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    """與 app.errors 相同的 K10 錯誤格式（本檔不依賴 FastAPI，所以自己組）。"""
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}}, headers=headers)


def _etag(st: os.stat_result) -> str:
    return f'"{st.st_size:x}-{st.st_mtime_ns:x}"'


def _if_range_ok(if_range: str | None, etag: str, last_modified: str) -> bool:
    """If-Range 條件成立（或沒有這個標頭）才可以用 Range。弱 ETag（W/）依 RFC 不能用於 If-Range。"""
    if not if_range:
        return True
    value = if_range.strip()
    if value.startswith('"'):
        return value == etag
    return value == last_modified


def _iter_file(f: BinaryIO, start: int, length: int) -> Iterator[bytes]:
    try:
        f.seek(start)
        remaining = length
        while remaining > 0:
            chunk = f.read(min(CHUNK_SIZE, remaining))
            if not chunk:                # 檔案在串流途中被截短：提早結束（連線會因 Content-Length 不符而中斷）
                break
            remaining -= len(chunk)
            yield chunk
    finally:
        f.close()


def serve_file(
    path: str | Path, *, media_type: str | None = None, range_header: str | None = None,
    if_range: str | None = None, head: bool = False,
) -> Response:
    """以 Range 規則回應檔案。檔案不存在丟 FileNotFoundError（呼叫端轉 404）。"""
    f = open(path, "rb")
    try:
        st = os.fstat(f.fileno())
        size = st.st_size
        etag = _etag(st)
        last_modified = formatdate(st.st_mtime, usegmt=True)
        headers = {
            "Accept-Ranges": "bytes",
            "ETag": etag,
            "Last-Modified": last_modified,
            # 每次都向伺服器確認：音檔可能被使用者刪除；Range 請求本身不受影響
            "Cache-Control": "private, no-cache",
            "X-Content-Type-Options": "nosniff",
        }
        try:
            rng = parse_range(range_header, size) if _if_range_ok(if_range, etag, last_modified) else None
        except RangeNotSatisfiable:
            f.close()
            return error_response(416, "RANGE_NOT_SATISFIABLE", "要求的播放範圍超出音檔大小",
                                  {**headers, "Content-Range": f"bytes */{size}"})
        if rng is None:
            status, start, length = 200, 0, size
        else:
            start, end = rng
            status, length = 206, end - start + 1
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        headers["Content-Length"] = str(length)
        media = media_type or media_type_for(path)
        if head:
            f.close()
            return Response(status_code=status, headers=headers, media_type=media)
        return StreamingResponse(_iter_file(f, start, length), status_code=status, headers=headers, media_type=media)
    except BaseException:
        f.close()
        raise
