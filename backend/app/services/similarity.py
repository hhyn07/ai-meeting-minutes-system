"""文字相似度（S0-A 提供給 M01 去重、M05 合併、M14 評估共用）。"""
import difflib
import unicodedata


def normalize(text: str) -> str:
    """去掉空白與標點符號、全形轉半形、英文轉小寫。"""
    text = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(ch for ch in text if not ch.isspace() and not unicodedata.category(ch).startswith("P"))


def similar(a: str, b: str) -> float:
    """0.0～1.0。正規化後以 difflib.SequenceMatcher 的 ratio 計算；兩邊都是空字串視為相同（1.0）。"""
    na, nb = normalize(a), normalize(b)
    if not na and not nb:
        return 1.0
    if not na or not nb:
        return 0.0
    return difflib.SequenceMatcher(None, na, nb).ratio()
