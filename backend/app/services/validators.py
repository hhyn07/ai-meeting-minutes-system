"""M01 語意驗證（規格書 v1.1 §5.3、v1.0 §6.4）：負責人、期限、去重、來源未確認比例。

全部是純函式；由 plugins/validation.py 登記為後處理序號 200（負責人與期限）、300（去重）與
meeting_view（unverified_ratio）。原則：寧缺勿濫——無法在逐字稿找到依據的就清掉。
"""
import os
import re
import unicodedata
from typing import Any, Callable, Iterable, Sequence, TypeVar

from ..schemas import UNASSIGNED
from .similarity import similar

# 初始值，未經驗證；待 M14 或自編樣本校正（R-7）
DEDUP_SIM_THRESHOLD = float(os.getenv("DEDUP_SIM_THRESHOLD", "0.8"))
DEDUP_MAX_SOURCE_GAP = 2
UNVERIFIED_WARN_RATIO = 0.5

# ---------- 正規化 ----------

_CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9}
_CN_NUM = re.compile(r"[零〇一二兩三四五六七八九十]+")


def _cn_to_int(s: str) -> int | None:
    """一～九十九的中文數字轉成整數（十、十二、二十、二十五）；其他回傳 None。"""
    if "十" in s:
        tens, _, ones = s.partition("十")
        if (tens and tens not in _CN_DIGITS) or (ones and ones not in _CN_DIGITS) or len(s) > 3:
            return None
        return (_CN_DIGITS[tens] if tens else 1) * 10 + (_CN_DIGITS[ones] if ones else 0)
    if len(s) == 1:
        return _CN_DIGITS.get(s)
    return None


def normalize(text: str) -> str:
    """全形轉半形、中文數字轉阿拉伯數字、統一星期與「這／本」的說法、去空白。"""
    t = unicodedata.normalize("NFKC", text or "")
    t = re.sub(r"星期|禮拜|周", "週", t)
    t = re.sub(r"週[日天]", "週7", t)
    t = re.sub(r"這(?=週|個?月)", "本", t).replace("個月", "月")
    t = _CN_NUM.sub(lambda m: str(v) if (v := _cn_to_int(m.group())) is not None else m.group(), t)
    t = t.replace("號", "日")
    # 數字日期統一成「M月D日」，讓「11/20」能對上逐字稿的「十一月二十號」
    t = re.sub(r"(?<!\d)(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})(?!\d)",
               lambda m: f"{m[1]}年{int(m[2])}月{int(m[3])}日", t)
    t = re.sub(r"(?<![\d/\-.])(\d{1,2})[/\-.](\d{1,2})(?![\d/\-.])", lambda m: f"{int(m[1])}月{int(m[2])}日", t)
    return re.sub(r"\s+", "", t)


# ---------- 負責人 ----------

def check_owner(owner: str, participants: Sequence[str], segments: Iterable[dict[str, Any]]) -> str:
    """負責人不在參與者名單、也沒出現在逐字稿（說話者或文字）→「未指定」。名單為空時只看逐字稿。"""
    name = normalize(owner)
    if not name or owner == UNASSIGNED:
        return owner
    if any(normalize(p) == name for p in participants):
        return owner
    for s in segments:
        if normalize(s.get("speaker") or "") == name or name in normalize(s.get("text") or ""):
            return owner
    return UNASSIGNED


# ---------- 期限 ----------

_DUE_PATTERNS = [
    r"\d{1,4}[/\-.]\d{1,2}(?:[/\-.]\d{1,2})?",          # 2026/11/20、11-20、11.20
    r"\d{1,2}月\d{1,2}日?",                              # 11月20日
    r"\d{1,2}月[底初中]",                                # 11月底
    r"(?:下下|下|本|上)?週[1-7]",                         # 下週5、週3
    r"(?:下下|下|本|上)週|週末",                           # 下週、本週
    r"大後天|後天|明天|今天|今晚|明早",
    r"(?:下|本|上)月[底初中]?|月[底初中]",                 # 下月、本月底、月底
    r"年[底初中]|明年|今年",
    r"\d{1,2}日",                                        # 20日
    r"\d{1,2}點",                                        # 5點
]
_DUE_RE = re.compile("|".join(f"(?:{p})" for p in _DUE_PATTERNS))


def due_keywords(due: str) -> list[str]:
    return _DUE_RE.findall(normalize(due))


def check_due(due: str | None, segments: Iterable[dict[str, Any]]) -> str | None:
    """期限的每一個關鍵詞都必須在逐字稿出現，否則清為 None（寧缺勿濫）。

    抽不出任何關鍵詞時（例：「盡快」），改為要求整段期限文字出現在逐字稿中。
    """
    if not due:
        return due
    transcript = normalize("".join(s.get("text") or "" for s in segments))
    keywords = due_keywords(due) or [re.sub(r"[^\w]", "", normalize(due))]
    return due if all(k and k in transcript for k in keywords) else None


# ---------- 去重 ----------

T = TypeVar("T")


def _close_sources(a: int | None, b: int | None, gap: int) -> bool:
    """來源相差 ≤ gap；任一方沒有來源時略過這個條件（視為符合）。"""
    return a is None or b is None or abs(a - b) <= gap


def _earlier(a: int | None, b: int | None) -> bool:
    """a 的來源是否比 b 早（沒有來源的視為最晚）。"""
    return a is not None and (b is None or a < b)


def dedup(items: Sequence[T], text: Callable[[T], str], *, threshold: float = DEDUP_SIM_THRESHOLD,
          max_gap: int = DEDUP_MAX_SOURCE_GAP) -> list[T]:
    """來源相近且文字相似度 ≥ threshold 的視為重複，合併為一項，保留來源較早者。順序依保留項首次出現的位置。"""
    kept: list[T] = []
    for item in items:
        src = getattr(item, "source_idx", None)
        for i, k in enumerate(kept):
            ksrc = getattr(k, "source_idx", None)
            if _close_sources(src, ksrc, max_gap) and similar(text(item), text(k)) >= threshold:
                if _earlier(src, ksrc):
                    kept[i] = item
                break
        else:
            kept.append(item)
    return kept


# ---------- 來源未確認比例 ----------

def unverified_ratio(action_items: Iterable[dict[str, Any]], decisions: Iterable[dict[str, Any]]) -> float:
    """待辦＋決議中「來源未確認」的比例。手動新增（origin=manual）的項目本來就沒有來源，不計入（K5）。"""
    items = [x for x in [*action_items, *decisions] if x.get("origin", "ai") != "manual"]
    if not items:
        return 0.0
    return sum(1 for x in items if x.get("source_idx") is None) / len(items)
