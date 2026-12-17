"""gemini-transcribe-1 的回應解析（純函式，不依賴第三方套件，方便獨立測試）。

專用轉寫模型與一般聊天模型不同：輸入只有音訊＋transcription_config，輸出是純文字（output_text），
開啟逐字時間戳記時，另在 steps[].content[].annotations[] 以 type == "word_info" 附上每個字的
text／start_offset／end_offset（例如 "0.100s"）。這裡把它整理成「句子＋開始秒數」。
"""
import re
from typing import Any, Iterable

SENTENCE_END = "。！？!?.；;…"
MAX_SEGMENT_CHARS = 60   # 與 STT 提示詞的「盡量不超過 60 字」一致
MAX_GAP_SEC = 1.5        # 兩字之間停頓超過這個秒數就另起一句


def _get(obj: Any, name: str, default: Any = None) -> Any:
    """SDK 物件（屬性）與 REST／dict 兩種形式都能取值。"""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def parse_offset(value: Any) -> float | None:
    """'0.100s'、'1.5'、1.5、{'seconds': 1, 'nanos': 500000000} → 秒；無法解析回傳 None。"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value >= 0 else None
    if isinstance(value, str):
        s = value.strip().lower()
        if s.endswith("s"):
            s = s[:-1].strip()
        try:
            v = float(s)
        except ValueError:
            return None
        return v if v >= 0 else None
    sec, nanos = _get(value, "seconds"), _get(value, "nanos")
    if sec is not None or nanos is not None:
        try:
            return max(0.0, float(sec or 0) + float(nanos or 0) / 1e9)
        except (TypeError, ValueError):
            return None
    return None


def extract_words(interaction: Any) -> list[dict]:
    """取出所有 word_info 標註 → [{text, start, end}]（start／end 為秒，缺值為 None）。"""
    words: list[dict] = []
    for step in _get(interaction, "steps") or []:
        for content in _get(step, "content") or []:
            for ann in _get(content, "annotations") or []:
                if str(_get(ann, "type", "")) != "word_info":
                    continue
                text = _get(ann, "text")
                if not isinstance(text, str) or not text.strip():
                    continue
                words.append({"text": text.strip(),
                              "start": parse_offset(_get(ann, "start_offset")),
                              "end": parse_offset(_get(ann, "end_offset"))})
    return words


def _needs_space(a: str, b: str) -> bool:
    """只有兩側都是半形英數時才補空白（中文與中英交界不補）。"""
    return bool(a) and bool(b) and a[-1].isascii() and a[-1].isalnum() and b[0].isascii() and b[0].isalnum()


def join_tokens(tokens: Iterable[str]) -> str:
    out = ""
    for t in tokens:
        out += (" " if _needs_space(out, t) else "") + t
    return out


def group_words(words: list[dict], max_chars: int = MAX_SEGMENT_CHARS, max_gap: float = MAX_GAP_SEC) -> list[tuple[float | None, str]]:
    """把逐字合併成句：遇到句末標點、超過字數上限或停頓過長就切開。回傳 [(開始秒數, 文字)]。"""
    segments: list[tuple[float | None, str]] = []
    cur: list[str] = []
    cur_start: float | None = None
    prev_end: float | None = None

    def flush() -> None:
        nonlocal cur, cur_start
        text = join_tokens(cur).strip()
        if text:
            segments.append((cur_start, text))
        cur, cur_start = [], None

    for w in words:
        gap_break = (cur and prev_end is not None and w["start"] is not None
                     and w["start"] - prev_end > max_gap)
        if gap_break or (cur and len(join_tokens(cur)) >= max_chars):
            flush()
        if not cur:
            cur_start = w["start"]
        cur.append(w["text"])
        if w["end"] is not None:
            prev_end = w["end"]
        if w["text"][-1] in SENTENCE_END:
            flush()
    flush()
    return segments


_SPLIT = re.compile(r"(?<=[。！？!?])\s*|\n+|(?<=[.;；])\s+")


def split_sentences(text: str) -> list[str]:
    """沒有逐字標註時的備援：把純文字依句末標點／換行切句。"""
    return [p.strip() for p in _SPLIT.split(text or "") if p and p.strip()]
