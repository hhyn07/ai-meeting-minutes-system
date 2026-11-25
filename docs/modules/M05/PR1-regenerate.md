# M05 PR 1：重新生成與合併

做了什麼、測試中找到的問題與處理、檢測結果、code review。範圍與驗收見 [README](README.md)。

## 檔案

**新增（後端）**

| 檔案 | 內容 |
|---|---|
| `services/merge.py` | 合併規則。**純函式**，只依賴 `similarity.similar`。`plan_merge()` 只規劃（回傳 `MergePlan`），不寫入；`is_locked()` 是 K4 的實作 |
| `db/regenerate.py` | 資料層。每個函式一個交易，`BEGIN IMMEDIATE` 後**重新讀取狀態**：`begin_regeneration`、`begin_retry`、`apply_regeneration`、`fail_regeneration` |
| `services/regenerate.py` | 請求解析、狀態分類、過時判斷、背景執行 `run_regeneration`。**不匯入 FastAPI／pydantic**（摘要流程呼叫時才延遲匯入），所以能單獨測試 |
| `routes/regenerate.py` | `POST /api/meetings/{id}/regenerate`（404 → 409 → 422） |
| `plugins/regenerate.py` | `add_meeting_view`：`summary_stale`、`generated_at` |
| `tests/test_merge.py`、`test_regenerate.py`、`test_contract_locks.py` | 見 README 驗證證據 |

**新增（前端）`frontend/src/modules/regenerate/`**：`api.ts`、`rules.ts`、`RegenerateDialog.tsx`、`Regenerate.tsx`（按鈕與觸發器）、`Banners.tsx`（重新生成中／失敗／過時）、`mock.ts`、`index.ts`，以及三支測試。

**修改既有檔案**：見 README「動到的共用檔」與[契約變更](../../changes/2026-11-24-m05-regeneration-seams.md)。

## 設計重點

1. **規則與寫入分離。** `plan_merge` 回傳「保留／更新／新增／重複／刪除」的清單，資料層照單執行。規則可以不開資料庫就測，寫入可以不管規則就測（planner 以參數傳入）。
2. **一個交易做完。** 待辦、決議、摘要、`generated_at`、狀態在同一個 `BEGIN IMMEDIATE` 交易內；任何例外整個回滾。測試讓決議的規劃丟例外，確認已套用的待辦變更也一起回滾。
3. **寫入前重驗狀態。** 路由層與背景任務看到的狀態和真正寫入之間有空窗。`apply_regeneration` 若發現不是「summarizing 且有摘要列」就丟 `NotRegenerable`（例：處理期間會議被刪除，什麼都不寫，也不蓋掉別人的狀態）。
4. **失敗不丟例外。** `run_regeneration` 是背景任務，丟例外只會留在伺服器日誌、使用者看不到。所有失敗都轉成「資料不動、回 `done`、`error_message`」。
5. **日誌衛生（H-7）。** 未預期的例外只記錄型別與發生位置（檔名:行號），不記錄例外訊息（可能夾帶逐字稿）；422 的訊息不回顯使用者輸入的欄位名稱；統計只有數量。測試用含「機密」字樣的例外驗證訊息與日誌都不外洩。
6. **來源欄位（K5）。** 呼叫端給的 `source_sec` 一律忽略，由資料層依 `source_idx` 對應句子的 `start_sec` 回填；不存在的句子編號變成「來源未確認」。

## 測試中找到的問題與處理

| # | 問題 | 怎麼找到的 | 處理 |
|---|---|---|---|
| E1 | **規格沒寫明的第二條資料遺失路徑**：只修 `prepare_retry` 不夠。舊版留下的 `failed`＋摘要列，按重試後雖不再被清除，但 `run_meeting` 仍走第一次生成，`save_summary` 會整批覆蓋人工內容 | 追蹤 R-1 的完整路徑時發現 | `run_meeting` 遇到已有摘要的會議改走合併（D7）；兩個測試：重試成功時人工內容仍在、重試失敗時資料不動且回 `done` |
| E2 | 我的測試替身遞迴（替換 `_planner` 後，替身又呼叫被替換的名稱 → `RecursionError`） | 第一次執行測試 | 測試錯誤，不是產品錯誤。先保存原函式再替換 |
| E3 | Mock 偷偷依賴 M04 的型別宣告（`ActionItem.due_date`、`Decision.edited_by_user` 是 M04 的 `api.ts` 以介面合併宣告的） | `tsc --strict` | 在 M05 自己的 `api.ts` 補上**同型別**的宣告（允許重複宣告）；已驗證含與不含 M04 的 `api.ts` 都能通過 |
| E4 | 其他模組的 Mock 把 `GET` 包成回傳複本（M02），M05 的 Mock 若走 `GET` 取得會議，修改不會持久 | 讀 M04 mock 檔頭的說明後確認 | 在 `mock/baseline.ts` 加一個 Mock 專用匯出 `liveMockMeeting()`（唯一動到的 Mock 共用檔，一個函式） |
| E6 | **CI 回報 `Regenerate.test.tsx` 有 10 項失敗**：測試輔助函式 `openDialog()` 只去找按鈕，**沒有 render 頁面**（`<body />` 是空的）。直接呼叫 `open()` 的 5 項通過，所有走 `openDialog()` 的 10 項失敗 | CI（本機沒有 jsdom／vitest，這個檔案在提交前**從未實際執行過**，文件裡也如實標為「未執行」） | `openDialog()` 改為自己 render。修正後仍未能本機執行，請以 CI 為準 |
| E7 | 修 E6 時逐項對照元件後發現另一個遲早會爆的問題：`queryByRole("checkbox")` 會抓到背後頁面的待辦「標記完成」checkbox，而不是對話框內的 | 對照 `ActionTable.tsx` | 改為 `within(dialog)` 限定範圍 |
| E5 | 變異驗證時第二次變異沒生效：兩次變異都少 1 個位元組且在同一秒內，Python 沿用了舊的 `.pyc` | 結果與預期不符 | 清快取、設 `PYTHONDONTWRITEBYTECODE=1` 後重做，四種變異全部被抓到 |

## 檢測結果

見 [README「驗證證據」](README.md#驗證證據)。

## Code review（自審）

| 面向 | 檢查與結論 |
|---|---|
| 競態 | 重複點擊：`begin_regeneration` 原子，兩執行緒競賽測試確認恰好一個成功。重新生成開始後的 M04 編輯：M04 在交易內重驗狀態，得到 409（測試涵蓋）。處理期間會議被刪除：no-op（測試涵蓋）。**沒有處理**：多行程部署（見 issues I-6） |
| 資料安全 | 鎖定項、手動項、已完成項在任何情況下都不被刪除或覆寫（性質測試 300 組隨機輸入＋全欄位組合的真實重新生成）。失敗與中斷後資料完全不變（快照相等） |
| 效能 | `plan_merge` 是 O(新×舊) 次相似度計算。實測 200×200 約 10 ms；最壞（來源全空、100×100）約 150 ms，在背景任務內，可接受 |
| 不穩定測試 | API 測試以輪詢 `settle()` 等待背景任務，不假設 TestClient 同步執行；執行緒競賽測試以 `Barrier` 對齊；沒有睡眠斷言 |
| 安全 | body 只接受 `rewrite_summary` 布林；未知欄位 422；不能由呼叫端寫入 `edited_by_user`、`origin`、`source_*`；訊息不回顯輸入 |
| 可及性 | 對話框 `role="dialog"`、`aria-modal`、標題與描述關聯；Esc 關閉；焦點移入並在關閉時還原；Tab 循環；進度橫幅 `role="status"`、失敗橫幅 `role="alert"`。**未用螢幕閱讀器實測** |
| 向下相容 | 回應只多欄位；`prepare_retry` 沒有摘要列時行為與原本相同；`repair_interrupted` 回傳值改為「修復的總數」（原本是標記為 failed 的數量），既有測試（回傳 3）仍通過 |
