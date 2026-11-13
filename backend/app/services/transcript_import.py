"""貼上或上傳的逐字稿解析：.srt、.vtt、有時間戳記的 .txt、無時間戳記的 .txt。

貼上的內容不做簡繁轉換，保留原文。
"""
import html
import re
from dataclasses import dataclass
from pathlib import Path

MAX_PLAIN_LINE = 200     # 無時間戳記的純文字：超過這個字數的行再依句末標點切分
LAST_CUE_SEC = 3.0       # 有時間戳記的 .txt：最後一句沒有下一句可參考時的長度


class TranscriptEmpty(Exception):
    """解析後沒有任何有效段落。"""


class TranscriptDecodeError(Exception):
    """不是 UTF-8 文字。"""


@dataclass
class Parsed:
    segments: list[dict]          # [{start, end, text, speaker}]
    has_timestamps: bool
    duration_sec: float | None
    fmt: str                      # srt / vtt / txt-timed / txt-plain


def decode_bytes(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")   # 容忍 BOM
    except UnicodeDecodeError:
        raise TranscriptDecodeError("逐字稿檔案必須是 UTF-8 編碼的文字檔") from None


# ---------- 格式判斷 ----------

_CUE = re.compile(
    r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[.,](\d{1,3})\s*-->\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")


def detect_format(text: str, filename: str | None = None) -> str:
    ext = Path(filename).suffix.lower() if filename else ""
    if ext in (".srt", ".vtt"):
        return ext[1:]
    head = text.lstrip()[:2000]
    if head.startswith("WEBVTT"):
        return "vtt"
    if _CUE.search(head):
        return "srt"
    return "txt"


def _sec(h: str | None, m: str, s: str, frac: str | None = None) -> float:
    v = int(h or 0) * 3600 + int(m) * 60 + int(s)
    if frac:
        v += int(frac) / (10 ** len(frac))
    return float(v)


# ---------- SRT / VTT ----------

def _clean_cue_text(raw: str) -> str:
    t = re.sub(r"\{\\[^}]*\}", "", raw)          # {\an8}
    t = re.sub(r"<[^>]+>", "", t)                # <i> <b> <v 名字> <c.class>
    t = html.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


def _parse_cues(text: str, fmt: str) -> list[dict]:
    segs: list[dict] = []
    blocks = re.split(r"\n\s*\n", text.strip())
    for block in blocks:
        lines = block.split("\n")
        if fmt == "vtt" and lines[0].strip().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        ti = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if ti is None:
            continue
        m = _CUE.search(lines[ti])
        if not m:
            continue
        start = _sec(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _sec(m.group(5), m.group(6), m.group(7), m.group(8))
        body = " ".join(ln.strip() for ln in lines[ti + 1:] if ln.strip())
        speaker = None
        vm = re.match(r"<v(?:\.[^\s>]*)?\s+([^>]+)>", body)   # VTT 的 <v 名字>
        if vm:
            speaker = vm.group(1).strip()[:20] or None
        content = _clean_cue_text(body)
        if not content:
            continue
        segs.append({"start": start, "end": max(end, start), "text": content, "speaker": speaker})
    return segs


# ---------- TXT ----------

_LINE_TS = re.compile(
    r"^\s*[\[(（【]?\s*(?:(\d{1,2}):)?(\d{1,3}):(\d{2})(?:[.,]\d{1,3})?\s*[\])）】]?\s*[-–—:：]?\s*(.*)$")


def _parse_timed_txt(lines: list[str]) -> list[dict]:
    segs: list[dict] = []
    pending: float | None = None
    for line in lines:
        m = _LINE_TS.match(line)
        if m:
            start = _sec(m.group(1), m.group(2), m.group(3))
            rest = m.group(4).strip()
            if rest:
                segs.append({"start": start, "text": rest})
                pending = None
            else:
                pending = start            # 時間戳記自成一行，文字在下一行
        else:
            t = line.strip()
            if pending is not None:
                segs.append({"start": pending, "text": t})
                pending = None
            elif segs:
                segs[-1]["text"] += " " + t   # 續行
            else:
                segs.append({"start": 0.0, "text": t})
    for i, s in enumerate(segs):
        nxt = segs[i + 1]["start"] if i + 1 < len(segs) else s["start"] + LAST_CUE_SEC
        s["end"] = max(nxt, s["start"])
        s["speaker"] = None
    return segs


def _parse_plain_txt(lines: list[str]) -> list[dict]:
    segs: list[dict] = []
    for line in lines:
        line = line.strip()
        parts = [line]
        if len(line) > MAX_PLAIN_LINE:
            parts = [p.strip() for p in re.split(r"(?<=[。！？!?])\s*", line) if p.strip()]
        for p in parts:
            segs.append({"start": 0.0, "end": 0.0, "text": p, "speaker": None})
    return segs


# ---------- 說話者前綴 ----------

_SPEAKER = re.compile(r"^([^\s：:]{1,20})[：:]\s*(\S.*)$")


def _extract_speakers(segs: list[dict]) -> None:
    """超過一半的行符合「名字：內容」時才解析說話者，避免把一般句子中的冒號誤判。"""
    if not segs:
        return
    matches = []
    for s in segs:
        m = _SPEAKER.match(s["text"])
        matches.append(m if m and not m.group(1).isdigit() else None)
    if sum(1 for m in matches if m) * 2 <= len(segs):
        return
    for s, m in zip(segs, matches):
        if m and not s.get("speaker"):
            s["speaker"] = m.group(1)
            s["text"] = m.group(2).strip()


# ---------- 入口 ----------

def parse_transcript(text: str, filename: str | None = None) -> Parsed:
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    fmt = detect_format(text, filename)
    if fmt in ("srt", "vtt"):
        segs = _parse_cues(text, fmt)
        timed = True
    else:
        lines = [ln for ln in text.split("\n") if ln.strip()]
        # 時間戳記自成一行時，它與下一行的文字一起算作有時間戳記的內容
        timed_lines = 0
        for ln in lines:
            m = _LINE_TS.match(ln)
            if m:
                timed_lines += 1 if m.group(4).strip() else 2
        timed = bool(lines) and timed_lines * 2 > len(lines)     # 多數行有時間戳記才採用
        segs = _parse_timed_txt(lines) if timed else _parse_plain_txt(lines)
        fmt = "txt-timed" if timed else "txt-plain"
    segs = [s for s in segs if s["text"].strip()]
    if not segs:
        raise TranscriptEmpty("逐字稿沒有任何有效內容")
    _extract_speakers(segs)
    segs = [s for s in segs if s["text"].strip()]
    if not segs:
        raise TranscriptEmpty("逐字稿沒有任何有效內容")
    for s in segs:
        s["start"], s["end"] = round(s["start"], 2), round(s["end"], 2)
    duration = max(s["end"] for s in segs) if timed else None
    return Parsed(segs, timed, duration, fmt)
