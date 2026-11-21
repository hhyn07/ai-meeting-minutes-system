"""M01 語意驗證（規格書 v1.1 §5.3）：摘要後處理的負責人驗證、期限驗證、去重，以及「來源未確認比例」。

設計原則：**寧缺勿濫**。LLM 給的負責人、期限若在逐字稿裡找不到依據，就改成「未指定」或 null，
不替它猜；重複的待辦、決議合併成一項。所有規則都是純函式，不呼叫 LLM、不連資料庫。

| 序號 | 函式 | 規則 |
|---|---|---|
| 200 | validate_owners_and_due | 負責人不在參與者名單也沒出現在逐字稿 → 未指定；期限字樣在逐字稿找不到對應詞 → null |
| 300 | dedupe_items | 來源相同或相差 ≤ 2（任一方為空則略過）且相似度 ≥ 門檻 → 合併，保留來源較早者 |
| meeting_view | add_unverified_ratio | 待辦＋決議中「來源未確認」的比例，供前端顯示橫幅（> 50%） |

日誌衛生（H-7）：本模組不寫任何日誌；例外由 hooks 的隔離層記錄（只含擴充點名稱與例外類型）。
"""
from __future__ import annotations

import os
import re
import unicodedata
from typing import Any, Iterable, Optional

from ..schemas import UNASSIGNED
from . import similarity

# ---------- 設定 ----------

DEFAULT_DEDUP_SIM_THRESHOLD = 0.8      # 初始值，**未經驗證**（規格書 R-7）；待 M14 或自編樣本校正
DEDUP_SOURCE_GAP = 2                   # 來源句編號相差在此範圍內才可能是重複
UNVERIFIED_BANNER_RATIO = 0.5          # 比例「大於」此值才提示（剛好 50% 不提示）


def dedup_threshold() -> float:
    """環境變數 DEDUP_SIM_THRESHOLD（0～1）；空白、不是數字或超出範圍時使用預設值。呼叫時才讀，方便測試覆寫。"""
    raw = os.getenv("DEDUP_SIM_THRESHOLD", "").strip()
    try:
        v = float(raw) if raw else DEFAULT_DEDUP_SIM_THRESHOLD
    except ValueError:
        return DEFAULT_DEDUP_SIM_THRESHOLD
    return v if 0.0 <= v <= 1.0 else DEFAULT_DEDUP_SIM_THRESHOLD


# ============================================================
# 文字正規化（負責人、期限比對共用）
# ============================================================

_CN_DIGIT = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_RUN = re.compile(r"(?<!週)[零〇一二兩三四五六七八九十]+")   # 「週五」的五是星期，不轉數字


def _cn_run_to_arabic(run: str) -> str:
    """連續的中文數字 → 阿拉伯數字。認得：單字（三）、十位（十、十一、二十、二十五）、
    逐位書寫（二〇二六）。其他形式（例如「一百」）原樣保留，不猜。"""
    if "十" in run:
        if run.count("十") != 1:
            return run
        before, after = run.split("十")
        if len(before) > 1 or len(after) > 1:
            return run
        if (before and before not in _CN_DIGIT) or (after and after not in _CN_DIGIT):
            return run
        return str((_CN_DIGIT[before] if before else 1) * 10 + (_CN_DIGIT[after] if after else 0))
    if any(ch not in _CN_DIGIT for ch in run):
        return run
    return "".join(str(_CN_DIGIT[ch]) for ch in run)


def _canon_numbers(text: str) -> str:
    return _CN_RUN.sub(lambda m: _cn_run_to_arabic(m.group(0)), text)


def fold(text: str) -> str:
    """全形轉半形、英文轉小寫（NFKC）。保留空白與標點，供英文名字的詞界比對。"""
    return unicodedata.normalize("NFKC", text or "").lower()


def _squash(text: str) -> str:
    """去掉所有空白與標點（中文名字、片語比對用）。"""
    return "".join(ch for ch in text if not ch.isspace() and not unicodedata.category(ch).startswith("P"))


# ============================================================
# 規則 1：負責人
# ============================================================

_ASCII_NAME = re.compile(r"^[a-z0-9 ._'\-]+$")


class TranscriptIndex:
    """把逐字稿（說話者＋文字）整理成可重複查詢的形式，避免每個項目都重新掃描。"""

    def __init__(self, segments: Iterable[dict[str, Any]]):
        speakers: list[str] = []
        texts: list[str] = []
        for s in segments:
            if s.get("speaker"):
                speakers.append(str(s["speaker"]))
            texts.append(str(s.get("text") or ""))
        self.folded_speakers = [fold(x) for x in speakers]
        self.folded_text = fold("\n".join(texts))                 # 保留空白與標點（英文詞界）
        self.squashed = _squash(self.folded_text)                  # 去空白與標點（中文）
        self.numeric = _squash(_canon_time(self.folded_text))      # 期限比對用（數字與時間詞正規化）
        self.squashed_speakers = [_squash(x) for x in self.folded_speakers]

    def mentions(self, name: str) -> bool:
        """名字是否出現在說話者或逐字稿文字。英文名字要整詞比對（避免 "a" 命中任何英文字）。"""
        name = fold(name).strip()
        if not name:
            return False
        if _ASCII_NAME.match(name):
            pat = re.compile(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])")
            return any(pat.search(sp) for sp in self.folded_speakers) or bool(pat.search(self.folded_text))
        flat = _squash(name)
        if not flat:
            return False
        if len(flat) < 2:       # 單一個中文字幾乎在任何逐字稿都找得到，只接受「說話者標籤剛好就是它」
            return flat in self.squashed_speakers
        return any(flat in sp for sp in self.squashed_speakers) or flat in self.squashed


def _in_participants(name: str, participants: list[str]) -> bool:
    """名字是否在參與者名單：整個相同，或一方包含另一方（至少 2 字，容許暱稱「小明」對「王小明」）。"""
    flat = _squash(fold(name))
    if not flat:
        return False
    for p in participants:
        pf = _squash(fold(p))
        if not pf:
            continue
        if flat == pf:
            return True
        short, long_ = sorted((flat, pf), key=len)
        if len(short) >= 2 and short in long_ and not (_ASCII_NAME.match(short) and _ASCII_NAME.match(long_)):
            return True
    return False


def verify_owner(owner: str, participants: list[str], index: TranscriptIndex) -> str:
    """回傳驗證後的負責人。

    - 已是「未指定」→ 原樣。
    - 多位負責人（「小明、小華」）→ 只保留有依據的名字，用「、」連接；全部沒依據 → 未指定。
    - 單一名字：在參與者名單，**或**出現在逐字稿 → 保留；否則 → 未指定。
    - 參與者名單為空時，只檢查逐字稿。
    """
    text = (owner or "").strip()
    if not text or text == UNASSIGNED:
        return UNASSIGNED
    known = [p for p in participants if p and p.strip()]

    def supported(name: str) -> bool:
        return (bool(known) and _in_participants(name, known)) or index.mentions(name)

    parts = [p.strip() for p in re.split(r"[、,，;；/／&＆+＋]+", text) if p.strip()]
    if len(parts) > 1:
        kept = [p for p in parts if supported(p)]
        return "、".join(kept) if kept else UNASSIGNED
    return text if supported(text) else UNASSIGNED


# ============================================================
# 規則 2：期限
# ============================================================

# 正規化（兩邊——due 與逐字稿——用同一組規則，所以只要說法等價就比得到）：
#   週／周／禮拜／星期 → 週；週天／週日 → 週日；這／本 → 本；個 在「這個月、下個禮拜」中去掉；
#   明日→明天、今日→今天、後日→後天；號→日；日期寫法統一成「M月D日」；中文數字 → 阿拉伯數字；
#   之內／以內→內、之後／以後→後。
_WEEK_WORDS = re.compile(r"禮拜|礼拜|星期|周")
_NO_DUE = {"無", "没有", "沒有", "未定", "待定", "未指定", "未提及", "不明", "無期限", "沒有期限", "尚未決定",
           "null", "none", "n/a", "na", "tbd", "-", "--", "—"}


def _canon_time(text: str) -> str:
    t = _WEEK_WORDS.sub("週", text)                     # 先統一「週」，數字轉換才知道哪些「五」是星期
    t = t.replace("週天", "週日")
    t = _canon_numbers(t)
    t = re.sub(r"(\d)個(?=週)", r"\1", t)                # 2個週後 → 2週後
    t = re.sub(r"(?:這|本|下|上)個(?=[週月])", lambda m: m.group(0)[0], t)       # 這個月→這月、下個週→下週
    t = t.replace("這週", "本週").replace("這月", "本月").replace("這年", "本年")
    t = t.replace("明日", "明天").replace("今日", "今天").replace("後日", "後天")
    t = re.sub(r"[之以]([內後])", r"\1", t)
    # 日期寫法 → M月D日（先處理有年份的，再處理沒有年份的）
    t = re.sub(r"(?<!\d)\d{4}\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})\s*[日號号]?",
               lambda m: f"{int(m.group(1))}月{int(m.group(2))}日", t)
    t = re.sub(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*[日號号]?",
               lambda m: f"{int(m.group(1))}月{int(m.group(2))}日", t)
    t = re.sub(r"(?<![\d/])(\d{1,2})\s*/\s*(\d{1,2})(?![\d/])",
               lambda m: f"{int(m.group(1))}月{int(m.group(2))}日", t)
    t = re.sub(r"(?<!\d)(\d{1,2})\s*[號号]", lambda m: f"{int(m.group(1))}日", t)
    t = re.sub(r"(\d+)\s*日(內|後)", r"\1天\2", t)                               # 5日內 → 5天內
    return t


# 關鍵詞：每一條 regex 獨立比對（可以重疊），所以「下週五」同時產生「下週」與「週五」。
_KEYWORD_PATTERNS = [
    re.compile(r"(?<!\d)\d{1,2}月\d{1,2}日"),                  # 完整日期（11月25日）
    re.compile(r"(?<!\d)\d{1,2}月(?!\d{1,2}日)"),              # 只有月（11月）
    re.compile(r"(?<![\d月])\d{1,2}日"),                       # 只有日（25日）
    re.compile(r"\d+(?:個月|週|天)(?:內|後)"),                 # 兩週內、三天後、2個月內
    re.compile(r"(?:下下|下|本|上)週(?!末)"),                  # 下週、本週
    re.compile(r"(?:下下|下|本|上)月"),                        # 下月、本月
    re.compile(r"週[一二三四五六日]"),                         # 週五
    re.compile(r"週末|月底|月初|月中|年底|年初|明年|今年|本年"),
    re.compile(r"大後天|後天|明天|今天|隔天|當天|今晚|明晚|今早|明早"),
    re.compile(r"下次(?:會議|開會|例會|聚會)|會議前|會前|會後|開會前"),
]


def extract_due_keywords(due: str) -> list[str]:
    """從期限字樣抽出可驗證的關鍵詞（已正規化、去重、保持出現順序）。抽不到時回傳空串列。"""
    t = _squash(_canon_time(fold(due)))
    found: list[tuple[int, str]] = []
    for pat in _KEYWORD_PATTERNS:
        for m in pat.finditer(t):
            found.append((m.start(), m.group(0)))
    found.sort()
    seen, out = set(), []
    for _, kw in found:
        if kw not in seen:
            seen.add(kw)
            out.append(kw)
    return out


def _kw_in(text: str, kw: str) -> bool:
    if kw[0].isdigit():                    # 數字開頭：前面不能再接數字（25日 不能命中 125日）
        return re.search(r"(?<!\d)" + re.escape(kw), text) is not None
    return kw in text


def verify_due(due: Optional[str], index: TranscriptIndex) -> Optional[str]:
    """回傳驗證後的期限；在逐字稿找不到依據時回傳 None。

    - 沒有期限、或是「無／未定」之類的字樣 → None。
    - 抽得出關鍵詞 → **每一個**關鍵詞都要在逐字稿找到（正規化後），否則 None。
    - 抽不到任何關鍵詞（例：「盡快」「Q4 結束前」）→ 整句（去掉結尾的「前」）要原樣出現在逐字稿，否則 None。
    """
    if due is None:
        return None
    text = str(due).strip()
    if not text or fold(text).strip() in _NO_DUE:
        return None
    keywords = extract_due_keywords(text)
    if keywords:
        return text if all(_kw_in(index.numeric, kw) for kw in keywords) else None
    phrase = _squash(_canon_time(fold(text)))
    phrase = re.sub(r"(?:之前|以前|前|為止|止)$", "", phrase)
    return text if phrase and phrase in index.numeric else None


# ============================================================
# 規則 3：去重
# ============================================================

def _gap_ok(a: Optional[int], b: Optional[int]) -> bool:
    """來源相同或相差 ≤ 2；任一方為空則略過此條件（視為通過）。"""
    if a is None or b is None:
        return True
    return abs(a - b) <= DEDUP_SOURCE_GAP


def _prefer(a: Any, b: Any) -> Any:
    """兩個重複項留哪一個：來源較早者；只有一方有來源則留有來源的；都沒有則留先出現的（a）。"""
    ia, ib = a.source_idx, b.source_idx
    if ia is None and ib is None:
        return a
    if ia is None:
        return b
    if ib is None:
        return a
    return b if ib < ia else a


def _owners_conflict(a: Any, b: Any) -> bool:
    """兩項待辦都有明確負責人且不同 → 是不同人的待辦，不算重複（即使文字很像）。"""
    oa, ob = getattr(a, "owner", UNASSIGNED), getattr(b, "owner", UNASSIGNED)
    if oa == UNASSIGNED or ob == UNASSIGNED:
        return False
    return _squash(fold(oa)) != _squash(fold(ob))


def dedupe(items: list[Any], text_of, threshold: float, *, check_owner: bool = False) -> list[Any]:
    """貪婪去重，結果由輸入順序決定（同輸入同輸出）。保留項目維持原本的相對順序。

    每個新項目依序與「已保留」的項目比較，第一個符合條件者視為重複；兩者留下來源較早的那一項，
    並把被丟棄那項有、而留下那項沒有的欄位（待辦的 owner、due）補上。
    """
    kept: list[Any] = []
    for item in items:
        match = None
        for i, k in enumerate(kept):
            if not _gap_ok(k.source_idx, item.source_idx):
                continue
            if check_owner and _owners_conflict(k, item):
                continue
            if similarity.similar(text_of(k), text_of(item)) >= threshold:
                match = i
                break
        if match is None:
            kept.append(item)
            continue
        old = kept[match]
        winner, loser = (old, item) if _prefer(old, item) is old else (item, old)
        kept[match] = _fill_missing(winner, loser)
    return kept


def _fill_missing(winner: Any, loser: Any) -> Any:
    """待辦：留下者的負責人是「未指定」、期限為空時，用被丟棄者的補上。決議沒有這些欄位，原樣回傳。"""
    if not hasattr(winner, "owner"):
        return winner
    update: dict[str, Any] = {}
    if winner.owner == UNASSIGNED and loser.owner != UNASSIGNED:
        update["owner"] = loser.owner
    if not winner.due and loser.due:
        update["due"] = loser.due
    return winner.model_copy(update=update) if update else winner


# ============================================================
# 擴充點：後處理器與 meeting view
# ============================================================

def validate_owners_and_due(out, ctx):
    """序號 200：負責人與期限驗證。"""
    index = TranscriptIndex(ctx.segments)
    participants = list(ctx.participants or [])
    actions = [a.model_copy(update={"owner": verify_owner(a.owner, participants, index),
                                    "due": verify_due(a.due, index)})
               for a in out.action_items]
    return out.model_copy(update={"action_items": actions})


def dedupe_items(out, ctx):
    """序號 300：待辦與決議各自去重（待辦以 task、決議以 content 比對）。"""
    threshold = dedup_threshold()
    actions = dedupe(list(out.action_items), lambda a: a.task, threshold, check_owner=True)
    decisions = dedupe(list(out.decisions), lambda d: d.content, threshold)
    return out.model_copy(update={"action_items": actions, "decisions": decisions})


def unverified_ratio(action_items: Optional[list[dict]], decisions: Optional[list[dict]]) -> Optional[float]:
    """待辦＋決議中「來源未確認」的比例（0～1）；沒有任何項目時回傳 None。

    來源未確認＝source_idx 與 source_sec 都是 null（K5）。手動新增（origin = 'manual'）的項目沒有來源是
    正常的，不列入分子也不列入分母（K5：UI 顯示「手動新增」）。
    """
    rows = [r for r in list(action_items or []) + list(decisions or []) if r.get("origin") != "manual"]
    if not rows:
        return None
    bad = sum(1 for r in rows if r.get("source_idx") is None and r.get("source_sec") is None)
    return bad / len(rows)


def add_unverified_ratio(meeting: dict) -> None:
    """add_meeting_view：在 GET /meetings/{id} 加上 unverified_ratio（唯讀，只新增欄位）。
    只有 done 的會議才有待辦與決議；其他狀態不加欄位。"""
    if meeting.get("status") != "done":
        return
    meeting["unverified_ratio"] = unverified_ratio(meeting.get("action_items"), meeting.get("decisions"))
