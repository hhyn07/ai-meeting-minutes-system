"""ffprobe 驗證與長度、ffmpeg 轉碼並切成適合送給 Gemini 的 mp3 小段。"""
import json
import re
import subprocess
from pathlib import Path
from typing import NamedTuple


class NotAudioError(Exception):
    """ffprobe 判定不是可用音檔。"""


class Chunk(NamedTuple):
    path: Path
    offset: float     # 這一段在整份音檔中的起點（秒）
    duration: float   # 這一段的實際長度（秒）


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _decode_duration(path: Path) -> float | None:
    """容器沒寫長度（常見於 MediaRecorder 產生的 webm）時，實際解碼一遍取得長度。"""
    try:
        p = _run(["ffmpeg", "-v", "error", "-nostats", "-progress", "pipe:1", "-i", str(path),
                  "-vn", "-f", "null", "-"], timeout=600)
    except subprocess.TimeoutExpired:
        return None
    if p.returncode != 0:
        return None
    last = None
    for m in re.finditer(r"out_time_us=(\d+)", p.stdout):
        last = int(m.group(1))
    return last / 1_000_000 if last else None


def probe_duration(path: Path) -> float:
    """回傳音檔長度（秒）。不是可用音檔時丟 NotAudioError。"""
    try:
        p = _run(["ffprobe", "-v", "error", "-print_format", "json",
                  "-show_format", "-show_streams", str(path)], timeout=60)
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        raise NotAudioError(f"ffprobe 執行失敗：{e}") from e
    if p.returncode != 0:
        raise NotAudioError(p.stderr.strip() or "ffprobe 無法讀取檔案")
    try:
        info = json.loads(p.stdout or "{}")
    except json.JSONDecodeError as e:
        raise NotAudioError("ffprobe 輸出無法解析") from e
    if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
        raise NotAudioError("檔案中沒有音訊串流")

    candidates = [info.get("format", {}).get("duration")]
    candidates += [s.get("duration") for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    for c in candidates:
        try:
            d = float(c)
            if d > 0:
                return d
        except (TypeError, ValueError):
            continue
    d = _decode_duration(path)
    if d and d > 0:
        return d
    raise NotAudioError("無法取得音檔長度")


MIN_CHUNK_SEC = 0.5   # 尾端比這更短的殘段不送出（沒有可辨識的內容）


def encode_chunks(src: Path, out_dir: Path, chunk_sec: int, bitrate_kbps: int = 48) -> list[Chunk]:
    """轉成 16 kHz 單聲道 mp3 並每 chunk_sec 秒切一段（Gemini 接受 mp3；48 kbps 時 10 分鐘約 3.6 MB）。

    每段的起點以前面各段「實際長度」累加，避免切點誤差累積。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = out_dir / "chunk_%03d.mp3"
    p = _run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
              "-c:a", "libmp3lame", "-b:a", f"{bitrate_kbps}k",
              "-f", "segment", "-segment_time", str(int(chunk_sec)), "-reset_timestamps", "1",
              str(pattern)], timeout=3600)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg 轉檔失敗：{p.stderr.strip()[-300:]}")
    files = sorted(out_dir.glob("chunk_*.mp3"))
    chunks: list[Chunk] = []
    offset = 0.0
    for i, f in enumerate(files):
        try:
            d = probe_duration(f)
        except NotAudioError:
            d = 0.0
        if d < MIN_CHUNK_SEC and i == len(files) - 1 and chunks:
            continue
        chunks.append(Chunk(f, offset, d))
        offset += d
    if not chunks:
        raise RuntimeError("ffmpeg 沒有產生任何音訊段落")
    return chunks
