# M05 PR 1：合併規則（純函式）

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/m05-merge`（疊在 M01 `a/m01-validation` 上；用到 S0-A 的 `similarity.similar`） |
| 新增檔案 | `services/merge.py`、`tests/test_merge.py` |
| 動到共用檔 | 否 |

## 1. 做了什麼

`plan_merge(old, new, text_key)` 只產生**合併計畫**，不碰資料庫；真正寫入資料庫在 PR 2（單一交易）。

| 計畫欄位 | 意義 |
|---|---|
| `keep` | 不動的舊項目 id（鎖定項、沒對應到但已完成的項目） |
| `update` | `(舊 id, 新欄位)`：沿用舊項目的 `id`、`is_done`、`is_new`、`edited_by_user`、`origin`，其他欄位用新結果 |
| `insert` | 新增的項目，帶 `is_new = 1` |
| `delete` | 刪除的舊項目 id（未鎖定、未完成、沒對應到） |
| `dropped` | 和鎖定項重複而捨棄的新項目（方便記錄與測試） |

**判定「同一項」：** 來源相差 ≤ 2（任一方沒有來源就略過這個條件），而且 `similar()` ≥ `MERGE_SIM_THRESHOLD`（初始 0.6，未經驗證）。

**配對方式：** 一對一貪婪配對。分數高的先配，同分時依新項目順序、再依舊項目 id 排序，所以同樣的輸入一定得到同樣的結果。先和鎖定項配對（配到的新項目捨棄），剩下的再和未鎖定項配對。

**鎖定（K4）：** `edited_by_user = 1` 或 `origin = 'manual'`。勾選完成（`is_done`）和 `is_new` 不算。

## 2. 個別功能檢測

`tests/test_merge.py`（19 項）：

| 測試 | 內容 | 對應驗收 |
|---|---|---|
| `test_acceptance_1_edited_manual_and_done_survive` | 人工改過、手動新增、已完成的都在 `keep`；沒人碰過的被刪除 | 1 |
| `test_acceptance_2_duplicate_of_locked_is_dropped` | 和鎖定項幾乎一樣的新待辦被捨棄 | 2 |
| `test_acceptance_3_new_items_marked_is_new` | 新增的都帶 `is_new = 1`，而且不帶 id | 3 |
| `test_matched_unlocked_reuses_id_and_is_done_updates_content` | 對應到時沿用 id；`is_done`、`is_new` 不在更新欄位內（＝沿用舊值）；內容和負責人更新 | 規則 3 |
| `test_threshold_exactly_equal_matches_and_just_above_does_not` | 剛好等於門檻 → 配對；比門檻高 0.01 → 不配對 | 7 |
| `test_source_gap_boundary` ×2 | 相差 2 → 配對；相差 3 → 不配對 | 7 |
| `test_missing_source_skips_gap_condition` ×3 | 舊、新、兩邊沒有來源時都略過來源條件 | 7 |
| `test_one_to_one_two_new_items_cannot_both_match_one_locked` | 兩個新項目不能同時對到同一個鎖定項 | 一對一 |
| `test_greedy_prefers_highest_score` | 有兩個候選時選分數最高的 | 貪婪 |
| `test_deterministic_same_input_same_output` | 打亂舊項目順序 5 次，結果都相同 | 確定性 |
| `test_decisions_use_content_key` | 決議用 `content` 比對 | — |
| `test_is_locked_k4` ×5 | 只有 `edited_by_user` 或 `manual` 算鎖定 | K4 |

本機結果：19 passed。完整 Docker 驗證與 M02 一起在疊層最上面執行（見 M02 文件）。

## 3. 發生的錯誤與處理方式

本 PR 開發過程沒有遇到錯誤。

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 注意 | 新項目和鎖定項配對也採「一對一」：如果 AI 產生兩條都很像同一個鎖定項，第二條會被**新增**而不是捨棄 | 照規格書「比對為一對一貪婪配對」。若實際使用發現重複太多，可改為「和任何鎖定項相似就捨棄」→ [M05-001](issues.md) |
| CR-2 | 注意 | `MERGE_SIM_THRESHOLD` 0.6 未經驗證（R-7） | 環境變數可調；待 M14 校正 → [M05-002](issues.md) |
| CR-3 | 確認 | 配對時的排序鍵包含舊項目 id，沒有依賴輸入順序 | 由 `test_deterministic_same_input_same_output` 驗證 |
| CR-4 | 確認 | 更新時不從新結果帶入 `edited_by_user`、`origin` | 避免 AI 結果把鎖定狀態覆蓋掉 |
| CR-5 | 小 | 配對是 O(新 × 舊) | 每場會議通常不到 30 項，可以接受 |
| CR-6 | 注意 | 本 PR 沒有做破壞測試（故意弄壞程式看測試會不會失敗） | 測試都是直接對規則的輸入輸出斷言；PR 2 寫入資料庫時會加 `test_contract_locks` 雙重保護 |
