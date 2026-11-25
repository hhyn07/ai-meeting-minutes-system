# M05　重新生成與合併

規格：根目錄 [README.md](../../../README.md) §5.7。狀態：**程式與測試完成；真實 FastAPI 的 HTTP 層、前端元件測試（vitest／jsdom）、ESLint、`npm run build`、真瀏覽器與真 Gemini 都尚未在真環境執行**（見「驗證證據」，請以 CI 為準）。

## 驗收（§5.7）

| # | 驗收 | 結果 | 證據 |
|---|---|---|---|
| 1 | 手改一條待辦、手動新增一條、勾選一條完成 → 重新生成後三條都在，內容與勾選不變 | 通過（資料層） | `test_regenerate::test_edited_manual_and_done_items_survive…`、`test_contract_locks`（鎖定欄位全組合 × 真實重新生成）、`regenerate.mock.test.ts`。**HTTP 層**：`test_api_regenerate_done_meeting_returns_202_and_merges` 已寫好，未在本機執行 |
| 2 | 與鎖定項重複的新待辦不出現第二份 | 通過 | `test_new_item_duplicating_a_locked_item…`、決議版本、`test_merge` |
| 3 | 新增的項目 `is_new = 1`，使用者可確認 | 通過（資料層、Mock） | `test_new_items_get_is_new…`；確認走 M04 既有的 `PATCH is_new:false`（M04 測試涵蓋） |
| 4 | LLM 失敗 → 資料完全不變、狀態回 `done`、`error_message` 有原因 | 通過（資料層） | `test_llm_failure_leaves_everything_unchanged…`（整份資料快照相等）、交易回滾測試、`test_api_llm_failure…`（未執行） |
| 5 | 重新生成中途重啟 → 人工內容仍在、狀態回 `done`、可再按 | 通過 | `test_restart_during_regeneration_returns_to_done…`；變異驗證見下 |
| 6 | 重新生成期間 GET 仍回傳既有結果；前端唯讀並標示「重新產生中」 | 資料層通過；HTTP 與畫面**未執行** | `test_api_get_during_regeneration…`、`Regenerate.test.tsx`（均已寫好，需 CI） |
| 7 | 合併單元測試：鎖定、重複、更新、新增、刪除、已完成保留、門檻邊界、來源相差 2／3、來源為空 | 通過 | `test_merge.py`（33 項含參數化，性質測試 300 組隨機輸入） |
| 8 | 契約測試 `test_contract_locks`：fixtures 直接寫鎖定資料，不經 M04 端點 | 通過 | `test_contract_locks.py`（7 項）；另有靜態檢查「M05 的檔案不匯入 M04 的檔案」 |
| R-1 | `prepare_retry` 已有摘要列時不 `clear_summary`；`repair_interrupted` 把「有摘要列的 summarizing」改回 `done` | 通過（各有測試） | 還原成舊行為時測試會變紅（變異驗證） |
| O-4 | 重新生成期間 GET 回傳既有結果 | 程式完成；HTTP 測試未執行 | 見驗收 6 |

## 流程

```
POST /api/meetings/{id}/regenerate  body {rewrite_summary?: bool = false}
  404（K3）→ 409（狀態）→ 422（body）
  done 且有摘要 ──► begin_regeneration：summarizing（原子；重複點擊第二次 409）──► 202 {status: "summarizing"}
  failed 且沒有摘要列 ──► begin_retry：queued ──► 走一般管線（等同 /retry）──► 202 {status: "queued"}
  其餘（failed 但有摘要列、處理中、transcribed）──► 409 INVALID_STATE

背景 run_regeneration：以目前逐字稿呼叫摘要策略與後處理鏈（與第一次生成同一條路）
  成功 ──► apply_regeneration（單一交易）：合併待辦與決議 → 處理摘要 → generated_at → done、清 error_message
  失敗 ──► fail_regeneration：資料不動、回 done、error_message 寫原因（K7）
```

重新生成的定義（K7）：**狀態為 `summarizing` 且已有摘要列**。重新生成期間 M04 的所有寫入端點回 409（M04 在交易內重驗狀態）。

## 合併規則（`services/merge.py`，純函式）

「相近」＝ 來源句編號相差 ≤ 2（任一方為空則略過）**且** 文字相似度 ≥ 門檻（含等於；預設 0.6，環境變數 `MERGE_SIM_THRESHOLD`）。
配對為一對一貪婪：所有相近的 (新, 舊) 配對依「相似度高→低、新項目序號、舊項目順序」排序後依序取用，因此結果只取決於輸入，不依賴 dict／set 順序。

| 情況 | 處理 |
|---|---|
| 鎖定項（`edited_by_user = 1` 或 `origin = 'manual'`，K4） | 原樣保留 |
| 新項目配到鎖定項 | 視為重複，捨棄新項目 |
| 新項目配到未鎖定的舊 AI 項目 | 沿用舊項目的 `id`、`is_done`、`is_new`；內容、來源、`due_date` 以新結果更新 |
| 新項目沒配到 | 新增，`is_new = 1`、`origin = 'ai'` |
| 舊 AI 項目沒配到、未鎖定 | 刪除，**但 `is_done = 1` 者保留** |
| 摘要 `edited_by_user = 0` | 概要、重點、待確認事項整批取代 |
| 摘要 `edited_by_user = 1` | 預設保留概要與重點；`rewrite_summary = true` 才覆蓋（並把旗標清回 0）；待確認事項仍更新（見 D3） |
| 成功時 | `generated_at` 更新、`error_message` 清除、狀態 `done` |

## API

| 方法與路徑 | body | 成功 |
|---|---|---|
| `POST /api/meetings/{id}/regenerate` | `{rewrite_summary?: boolean}`（可省略） | 202，`{id, status}` |

| 狀況 | 狀態碼／代碼 |
|---|---|
| 會議不存在、不在範圍 | 404 `NOT_FOUND` |
| 處理中（含重複點擊）、transcribed、failed 但有摘要列 | 409 `INVALID_STATE`（各有專屬訊息） |
| body 不是物件、有未知欄位、`rewrite_summary` 不是布林 | 422 `VALIDATION_ERROR` |

`GET /api/meetings/{id}` 新增兩個欄位（`add_meeting_view`，只加不改）：`summary_stale`（`transcript_edited_at > generated_at`；任一為空為 false）、`generated_at`。沒有新增錯誤代碼（K10）。

## 決定（規格沒寫死、我選了的）

| # | 決定 | 理由 |
|---|---|---|
| D1 | 鎖定項也參與一對一配對，與未鎖定項依相似度競爭 | 規格寫「一對一貪婪」；代價見 [issues](issues.md) I-2 |
| D2 | 已完成但未鎖定的舊項目若有對應新項目，**內容會被更新**（只是保留 `is_done`） | K4 明定 `is_done` 不造成鎖定；規格只說「沿用 id 與 is_done，內容以新結果更新」 |
| D3 | 待確認事項（`open_questions`）一律以新結果取代，即使概要被人工改過 | M04 沒有編輯待確認事項的入口，保留只會讓它永遠過時。**這是對規格「預設保留人工版本」的一個解讀，請確認** |
| D4 | `rewrite_summary = true` 覆蓋後 `edited_by_user` 回到 0 | 覆蓋後概要與重點已沒有人工內容 |
| D5 | 新項目附加在列表最後（依 `id` 排序），不嘗試依來源句插入 | 保持既有項目順序穩定；使用者靠「新」標記辨識 |
| D6 | 重新生成失敗時 `failed_stage` 維持 NULL，`error_message` 寫原因，狀態 `done` | K7：失敗不得設為 `failed`（`failed` 的重試會走第一次生成的路徑） |
| D7 | `run_meeting` 若遇到「已有摘要」的會議（舊版留下的 `failed`＋摘要列，按重試）→ 走重新生成的合併，不走第一次生成 | 只修 `prepare_retry` 不夠：不清除後，`save_summary` 仍會整批覆蓋人工內容。這是我在分析 R-1 時發現規格沒明說的第二條遺失路徑 |
| D8 | 不記錄使用者刪除的項目（沒有「墓碑」）：刪掉的 AI 項目重新生成後可能再出現（標「新」） | 規格沒要求；M04 I-1 把這個決定交給 M05。見 [issues](issues.md) I-1 |
| D9 | 門檻 0.6 放在 `config.MERGE_SIM_THRESHOLD`（環境變數，非法值退回預設）；來源相差 2 固定 | 規格註明門檻待校正；相差 2 沒有校正需求 |
| D10 | 請求 body 以原始 JSON 接收，自己驗證 | 維持 404 → 409 → 422 的順序（M04 同做法） |

## 動到的共用檔（只有必要的接縫，詳見 [契約變更](../../changes/2026-11-24-m05-regeneration-seams.md)）

`db/meetings.py`（R-1）、`services/pipeline.py`（R-1、D7）、`routes/meetings_core.py`（O-4）、`config.py`（門檻）、`main.py`（日誌訊息）、`frontend/src/result/SummaryTab.tsx`、`ResultPage.tsx`（O-4 前端）、`frontend/src/mock/baseline.ts`（Mock 專用匯出）。其餘全部是新增檔案。

## 驗證證據

**實際執行過的**（沙箱沒有網路、沒有 fastapi／pydantic／pytest／node_modules，所以用自製的最小 pytest／vitest 相容執行器；這些執行器只用於本機驗證、不在交付物內）：

| 項目 | 結果 |
|---|---|
| `test_merge.py` | 33 通過 |
| `test_regenerate.py`（資料層、服務層、管線 R-1） | 79 通過；23 項 API 測試因缺 fastapi 跳過 |
| `test_contract_locks.py` | 7 通過 |
| 既有測試回歸比對（原始碼 vs 修改後，能在本機執行的檔案） | 結果完全相同（`test_edit_store` 75、`test_edit_rules` 125、`test_import` 12、`test_contract_access` 2 等） |
| 變異驗證（故意改壞再看測試是否變紅） | 門檻 `>=`→`>`、來源相差 `<=`→`<`、移除「已完成保留」、鎖定項不保留、`is_locked` 忽略 manual／把 is_done 當鎖定、`prepare_retry` 還原成無條件清除、`repair_interrupted` 還原成一律 failed、Mock 的 `is_new`／失敗時改資料／略過 409：**全部被測試抓到**，之後都已還原並確認 |
| 前端 `rules.test.ts`、`regenerate.mock.test.ts` | 26 通過 |
| `tsc --strict`（只含不依賴 React 的檔案：rules、api、mock、baseline，含與不含 M04 的 api.ts） | 無錯誤；過程中抓到並修正「Mock 偷偷依賴 M04 的型別宣告」 |
| 所有新增與修改的前端檔案以 esbuild 檢查語法 | 通過 |

**沒有執行的**（請以 CI 為準）：

| 項目 | 風險與最可能出錯的位置 |
|---|---|
| 真實 FastAPI／pydantic 下的整個後端測試套件，包含 `test_regenerate.py` 的 23 項 API 測試 | `Body(default=None)` 搭配 `Any` 在缺 body 時的行為；`BackgroundTasks` 在 TestClient 的執行時機（測試已用輪詢 `settle()` 不依賴同步） |
| `Regenerate.test.tsx`（15 項）、整個 vitest 套件 | 第一次 CI 有 10 項失敗（測試輔助函式漏了 render，已修正，見 PR1 E6、E7），修正版本**仍未在本機執行**。其餘風險：焦點管理、假計時器與輪詢（`shouldAdvanceTime` + `advanceTimersByTimeAsync`） |
| ESLint、`npm run build`、全專案 `tsc`、`test:zero-mod` | `react-hooks` 規則、React 元件的型別 |
| 真瀏覽器 E2E、真 Gemini、合併門檻 0.6 的實測校正 | 門檻是初始值，沒有任何真實會議資料驗證過 |
| 多程序／多工作者部署 | 背景任務是行程內的；`BEGIN IMMEDIATE` 保證資料庫層的互斥，但重啟修復假設單一服務行程 |

本機執行時用的假 pydantic 只能讓 `pipeline` 被匯入（驗證 `prepare_retry`／`run_meeting` 的邏輯），**不代表驗證過 pydantic 的行為**。

## 交接

- 合併後先看 CI。最先該看的是 `test_regenerate.py` 的 API 測試與 `Regenerate.test.tsx`。
- 要啟用「摘要可能過時」橫幅，需要 M08 寫入 `meetings.transcript_edited_at`；沒有 M08 時 `summary_stale` 永遠為 false（欄位與橫幅已就緒）。
- 校正門檻：用真實會議跑兩次生成，觀察「同一件事被當成新項目」與「不同事被覆蓋」，調 `MERGE_SIM_THRESHOLD`。
- `docs/README.md` 提到 hhyn07 曾在分支 `a/m05-merge` 做過 M05 的 PR 1。**那個分支不在這份 zip 裡，我沒看到也沒使用**，本實作是從目前（M04 之後）的程式重新做的；若該分支有不同的決定（門檻、保留規則），請對照 D1～D10 與 `issues.md`。
