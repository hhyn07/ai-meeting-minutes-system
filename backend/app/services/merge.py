"""M05 重新生成的合併規則（規格書 v1.1 §5.7、契約 K4）。

**純函式**：只依賴 `similarity.similar`（標準函式庫），沒有資料庫、FastAPI、pydantic，
所以可以單獨測試（tests/test_merge.py）。實際的寫入在 db/regenerate.py 的單一交易內。

`plan_merge(old, new, text_key=…)` 只「規劃」，不修改任何東西。回傳的 MergePlan 說明：

| 欄位 | 意義 |
|---|---|
| keep | 原樣保留的舊項目 id：鎖定項（K4），以及「沒有對應新項目、但已完成」的舊 AI 項目 |
| update | (舊項目 id, 新項目序號)：沿用舊項目的 id 與 is_done，內容以新結果更新 |
| insert | 新項目序號：新增，`is_new = 1` |
| duplicates | (新項目序號, 鎖定項 id)：新項目與鎖定項重複，捨棄新項目 |
| delete | 刪除的舊項目 id：沒有對應新項目、未鎖定、未完成的舊 AI 項目 |

每個舊項目 id 恰好出現在 keep／update／delete 其中之一；每個新項目序號恰好出現在
update／insert／duplicates 其中之一（測試以性質檢查驗證）。

配對規則
- 「相近」＝ 來源句編號相差 ≤ MAX_SOURCE_GAP（任一方為空則略過此條件）且 similar() ≥ 門檻（含等於）。
- 一對一貪婪：把所有相近的 (新, 舊) 配對依「相似度由高到低、新項目序號、舊項目順序」排序後，
  由前往後取，取走的新舊雙方不再參與。排序鍵完全由輸入決定，所以同輸入一定同輸出（不依賴 dict／set 順序）。
- 新項目配到鎖定項 → 重複（捨棄）；配到未鎖定的舊項目 → 更新；沒配到 → 新增。
- 鎖定項也參與配對（與未鎖定項同一輪、依相似度競爭）：這樣「一個鎖定項只吸收一個新項目」，
  與規格的「一對一」一致；已知限制見 docs/modules/M05/issues.md。
"""
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

from .similarity import similar as _similar

DEFAULT_THRESHOLD = 0.6      # 規格書 §5.7 的初始值（未經驗證，待校正）；呼叫端以 config.MERGE_SIM_THRESHOLD 傳入
MAX_SOURCE_GAP = 2           # 來源句編號相差上限（規格書 §5.7）


def is_locked(item: Mapping[str, Any]) -> bool:
    """K4：edited_by_user = 1 或 origin = 'manual' ＝ 鎖定（重新生成時原樣保留）。

    與 services/edit_rules.is_locked 語意相同，但這裡**自己實作**：M05 對 M04 只有軟依賴（沒有 M04 時以 fixtures
    驗證鎖定語意），所以 merge 不匯入 M04 的檔案。兩邊是否一致由 tests/test_contract_locks.py 比對。
    待辦的 is_done、is_new 不算內容修改，不造成鎖定（K4），因此這裡完全不看它們。
    """
    return bool(item.get("edited_by_user")) or item.get("origin") == "manual"


@dataclass(frozen=True)
class MergePlan:
    keep: tuple[int, ...]
    update: tuple[tuple[int, int], ...]
    insert: tuple[int, ...]
    duplicates: tuple[tuple[int, int], ...]
    delete: tuple[int, ...]


def _near(a: Any, b: Any, max_gap: int) -> bool:
    """來源句編號是否相近；任一方為空（來源未確認、手動項）則略過此條件。"""
    if a is None or b is None:
        return True
    return abs(a - b) <= max_gap


def plan_merge(
    old: Sequence[Mapping[str, Any]],
    new: Sequence[Mapping[str, Any]],
    *,
    text_key: str,
    threshold: float = DEFAULT_THRESHOLD,
    max_gap: int = MAX_SOURCE_GAP,
    similar: Callable[[str, str], float] = _similar,
) -> MergePlan:
    """規劃合併（待辦 text_key="task"，決議 text_key="content"）。

    old：目前資料庫裡的項目，每項需有 id、text_key、source_idx、edited_by_user、origin，可有 is_done。
    new：這次重新生成的項目，每項需有 text_key，可有 source_idx。
    old 的順序就是「舊項目順序」（呼叫端以 id 排序），new 的順序就是 LLM 輸出順序；兩者都會影響平手時的結果。
    """
    # 1. 所有相近的 (相似度, 新序號, 舊順序) 配對
    pairs: list[tuple[float, int, int]] = []
    for ni, n in enumerate(new):
        for oi, o in enumerate(old):
            if not _near(n.get("source_idx"), o.get("source_idx"), max_gap):
                continue
            score = similar(str(n[text_key]), str(o[text_key]))
            if score >= threshold:
                pairs.append((score, ni, oi))

    # 2. 一對一貪婪：相似度高者優先；平手時新序號小者、再來舊順序小者。
    pairs.sort(key=lambda p: (-p[0], p[1], p[2]))
    new_to_old: dict[int, int] = {}
    used_old: set[int] = set()
    for _, ni, oi in pairs:
        if ni in new_to_old or oi in used_old:
            continue
        new_to_old[ni] = oi
        used_old.add(oi)

    # 3. 依配對結果分類
    update: list[tuple[int, int]] = []
    duplicates: list[tuple[int, int]] = []
    insert: list[int] = []
    for ni in range(len(new)):
        oi = new_to_old.get(ni)
        if oi is None:
            insert.append(ni)
        elif is_locked(old[oi]):
            duplicates.append((ni, old[oi]["id"]))
        else:
            update.append((old[oi]["id"], ni))

    keep: list[int] = []
    delete: list[int] = []
    for oi, o in enumerate(old):
        if is_locked(o):
            keep.append(o["id"])                    # 鎖定項一律保留（不論有沒有配到新項目）
        elif oi in used_old:
            continue                                # 已列入 update
        elif o.get("is_done"):
            keep.append(o["id"])                    # 已完成的待辦不因重新生成而消失
        else:
            delete.append(o["id"])
    return MergePlan(keep=tuple(keep), update=tuple(update), insert=tuple(insert),
                     duplicates=tuple(duplicates), delete=tuple(delete))
