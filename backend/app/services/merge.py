"""M05 重新生成的合併規則（規格書 v1.1 §5.7 流程 3）。純函式：只產生「計畫」，不碰資料庫。

輸入是同一場會議的「舊項目」（資料庫中的待辦或決議）與「新項目」（重新生成的結果，已回填來源）。
規則：
1. 鎖定項（K4：edited_by_user=1 或 origin='manual'）原樣保留。
2. 新項目與某鎖定項「來源相近且文字相似」→ 視為重複，捨棄新項目。
3. 新項目與某未鎖定的舊 AI 項目符合同樣判定 → 沿用舊項目的 id 與 is_done（以及 is_new），內容以新結果更新。
4. 其餘新項目新增，is_new=1。
5. 沒有對應新項目的未鎖定舊 AI 項目刪除；但 is_done=1 者一律保留。
「來源相近」＝source_idx 相差 ≤ 2，任一方沒有來源就略過這個條件；「文字相似」＝similar() ≥ MERGE_SIM_THRESHOLD。
配對是一對一的貪婪配對：分數高的先配，同分依新項目順序、舊項目 id；同輸入一定得到同輸出。
"""
import os
from dataclasses import dataclass, field
from typing import Any

from .similarity import similar

# 初始值，未經驗證；待 M14 或自編樣本校正（R-7）
MERGE_SIM_THRESHOLD = float(os.getenv("MERGE_SIM_THRESHOLD", "0.6"))
MERGE_MAX_SOURCE_GAP = 2

# 更新既有項目時不從新結果帶過來的欄位（沿用舊值）
_PRESERVED_ON_UPDATE = ("id", "is_done", "is_new", "edited_by_user", "origin")


@dataclass
class MergePlan:
    keep: list[int] = field(default_factory=list)                     # 不動的舊項目 id
    update: list[tuple[int, dict[str, Any]]] = field(default_factory=list)  # (舊 id, 要寫入的新欄位)
    insert: list[dict[str, Any]] = field(default_factory=list)        # 新增（已帶 is_new=1）
    delete: list[int] = field(default_factory=list)                   # 刪除的舊項目 id
    dropped: list[dict[str, Any]] = field(default_factory=list)       # 與鎖定項重複而捨棄的新項目


def is_locked(item: dict[str, Any]) -> bool:
    """K4：人工修改過或手動新增的項目。is_done、is_new 的變更不算修改。"""
    return bool(item.get("edited_by_user")) or item.get("origin") == "manual"


def _close(a: int | None, b: int | None, gap: int) -> bool:
    return a is None or b is None or abs(a - b) <= gap


def _greedy_pairs(new: list[tuple[int, dict]], old: list[dict], text_key: str,
                  threshold: float, gap: int) -> list[tuple[int, dict]]:
    """回傳一對一配對 [(新項目索引, 舊項目)]。"""
    candidates = []
    for i, n in new:
        for o in old:
            if not _close(n.get("source_idx"), o.get("source_idx"), gap):
                continue
            score = similar(n.get(text_key, ""), o.get(text_key, ""))
            if score >= threshold:
                candidates.append((-score, i, o["id"], o))
    candidates.sort(key=lambda c: c[:3])
    used_new, used_old, pairs = set(), set(), []
    for _, i, oid, o in candidates:
        if i in used_new or oid in used_old:
            continue
        used_new.add(i)
        used_old.add(oid)
        pairs.append((i, o))
    return pairs


def plan_merge(old: list[dict[str, Any]], new: list[dict[str, Any]], text_key: str, *,
               threshold: float = MERGE_SIM_THRESHOLD, max_gap: int = MERGE_MAX_SOURCE_GAP) -> MergePlan:
    """text_key：待辦用 "task"，決議用 "content"。舊項目必須有唯一的 "id"。"""
    plan = MergePlan()
    locked = [o for o in old if is_locked(o)]
    unlocked = [o for o in old if not is_locked(o)]
    plan.keep.extend(o["id"] for o in locked)

    remaining = list(enumerate(new))
    # 規則 2：與鎖定項重複 → 捨棄新項目
    dup = {i for i, _ in _greedy_pairs(remaining, locked, text_key, threshold, max_gap)}
    plan.dropped = [n for i, n in remaining if i in dup]
    remaining = [(i, n) for i, n in remaining if i not in dup]

    # 規則 3：與未鎖定舊項目對應 → 沿用 id 與 is_done，內容更新
    matched_old = set()
    matched_new = set()
    for i, o in _greedy_pairs(remaining, unlocked, text_key, threshold, max_gap):
        fields = {k: v for k, v in new[i].items() if k not in _PRESERVED_ON_UPDATE}
        plan.update.append((o["id"], fields))
        matched_old.add(o["id"])
        matched_new.add(i)
    plan.update.sort(key=lambda u: u[0])

    # 規則 4：其餘新項目新增
    plan.insert = [{**{k: v for k, v in n.items() if k != "id"}, "is_new": 1}
                   for i, n in remaining if i not in matched_new]

    # 規則 5：沒對應到的未鎖定舊項目刪除，但已完成的保留
    for o in unlocked:
        if o["id"] in matched_old:
            continue
        (plan.keep if o.get("is_done") else plan.delete).append(o["id"])
    plan.keep.sort()
    plan.delete.sort()
    return plan
