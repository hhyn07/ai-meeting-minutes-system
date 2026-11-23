# M04　人工編輯・鎖定

規格：根目錄 [README.md](../../../README.md) §5.6。狀態：**程式與測試完成；真實 FastAPI 的 HTTP 層與 vitest 元件測試尚未在真環境執行**（見「驗證證據」，請以 CI 為準）。

## 驗收（§5.6）

| # | 驗收 | 結果 | 證據 |
|---|---|---|---|
| 1 | 改待辦內容 → `edited_by_user=1`；只勾選 → 不鎖定；手動新增 → `origin='manual'` | 通過 | `test_edit_rules`（plan_update 矩陣）、`test_edit_store`、`test_edit`、兩套瀏覽器 E2E（含 DB 內容檢查） |
| 2 | 非 done 會議所有寫入端點 409；別場會議的項目 id 404 | 通過 | `test_edit`（7 端點 × 5 狀態、跨會議、範圍隔離）、`test_edit_store`（狀態守門在交易內） |
| 3 | 摘要改過後 `summaries.edited_by_user=1` | 通過 | 同上；全端 E2E 讀 DB 確認 |
| 4 | 重新整理後編輯仍在；`is_new` 在編輯、勾選、確認後消失 | 通過 | 全端 E2E（真瀏覽器＋真 SQLite，`page.reload()` 後讀畫面與 DB） |

## 做了什麼

**後端（動了 3 個既有程式檔與 1 個既有測試的一行斷言，見 [契約變更](../../changes/2026-11-23-m04-item-fields-and-patch.md)）**

| 檔案 | 內容 |
|---|---|
| `services/edit_rules.py` | 欄位驗證、文字清理、鎖定規則。**純函式**（只用標準函式庫）；`plan_update()` 是鎖定規則的唯一實作 |
| `db/editing.py` | 寫入。每個函式一個交易，`BEGIN IMMEDIATE` 後**重新讀取會議狀態**（K7 的 TOCTOU 防護） |
| `routes/_edit.py` | 路由共用邏輯（底線開頭，不自動掛載）：404→409→422→項目 404 的檢查順序、例外轉統一錯誤格式 |
| `routes/summary_edit.py` | `PATCH /summary` |
| `routes/items_edit.py` | `POST／DELETE action-items`、`POST／PATCH／DELETE decisions` |
| `routes/items.py`（既有） | `PATCH action-items` 擴充（為什麼不在 items_edit.py：見契約變更） |

**前端（`frontend/src/modules/editing/`，不改任何共用檔）**：覆蓋 `result.summary.sections` 的 `overview`、`keyPoints`、`actions`、`decisions`（priority 10，只在 `done` 時覆蓋）；提供 `result.item.extraFields` 插入點；`mock.ts` 讓 Mock 模式可編輯；`rules.ts`／`state.ts` 是與後端對應的純邏輯。

## API

全部要求會議為 `done`。回應用統一錯誤格式；沒有新增錯誤代碼（K10）。

| 方法與路徑 | body | 成功 |
|---|---|---|
| `PATCH /api/meetings/{id}/summary` | `{overview?, key_points?: [{text, source_idx?}]}`，至少一個 | 200，`SummaryOut` |
| `POST …/action-items` | `{task, owner?, due?, due_date?}` | 201，`ActionItemOut` |
| `PATCH …/action-items/{item_id}` | `{task?, owner?, due?, due_date?, is_done?, is_new?: false}`，至少一個 | 200，`ActionItemOut` |
| `DELETE …/action-items/{item_id}` | — | 204 |
| `POST …/decisions` | `{content}` | 201，`DecisionOut` |
| `PATCH …/decisions/{item_id}` | `{content?, is_new?: false}` | 200，`DecisionOut` |
| `DELETE …/decisions/{item_id}` | — | 204 |

| 狀況 | 狀態碼／代碼 |
|---|---|
| 會議不存在、不在範圍（K3）、項目不屬於這場會議 | 404 `NOT_FOUND` |
| 處理中（queued／transcribing／summarizing） | 409 `INVALID_STATE`「會議處理中，無法編輯」 |
| 其他非 done（transcribed、failed） | 409 `INVALID_STATE`「會議尚未完成」 |
| 欄位驗證、未知欄位、空 body、來源句不存在 | 422 `VALIDATION_ERROR` |

驗證：概要 1–2000 字；task／content 1–500 字；owner ≤50（空白＝「未指定」）；due ≤50（空白＝null）；`due_date` 為 `YYYY-MM-DD` 有效日期或 null；key_points 1–7 項、每項 1–500 字。長度以 Unicode 碼位計算。

## 決定（規格沒寫死、我選了的）

| # | 決定 | 理由 |
|---|---|---|
| D1 | 以「值有沒有變」而不是「有沒有送這個欄位」判斷鎖定與寫入。沒有實際差異 → 不寫入、不鎖定、不動 `is_new` | 前端勾選時就算整列一起送，也不會誤鎖；誤鎖會讓使用者沒改過的 AI 內容被永久保留 |
| D2 | `is_new` 只接受 `false`（確認）；`true` → 422 | `true` 只該由 M05 重新生成時設定 |
| D3 | 未知欄位一律 422（`edited_by_user`、`origin`、`source_*` 不能由呼叫端寫入） | 避免從 API 直接解鎖或偽造來源 |
| D4 | `key_points[].source_idx` 指向不存在的句子 → 422；`source_sec` 一律忽略，由伺服器回填 | K5；靜默丟掉使用者的來源連結比報錯更糟 |
| D5 | 待辦、決議、重點的文字壓成單行（控制字元移除、換行→空白）；概要保留段落 | Markdown 匯出會把它們放進表格與清單，內部換行會讓版面錯亂（夾帶 `## 標題`）；與 LLM 輸出的 `LLMTextItem` 一致 |
| D6 | 重點每項上限 500 字 | 規格只寫概要與待辦；取與待辦、決議一致的值 |
| D7 | body 以原始 dict 接收、由純函式驗證（不用 pydantic 模型） | FastAPI 會在進路由「之前」驗證，處理中的會議收到格式錯誤的請求會回 422 而不是規格要求的 409；也讓驗證邏輯可脫離框架測試 |
| D8 | DELETE 回 204 無內容 | 慣例；前端 `request()` 已處理 204 |
| D9 | 手動新增的項目 `edited_by_user=0`、`origin='manual'`、`is_new=0`；之後再編輯會同時 `edited_by_user=1` | K4 兩者任一即鎖定；`edited_by_user` 保留「AI 產生的內容被改過」的意思 |
| D10 | 每次實際寫入都更新 `meetings.updated_at` | 與 `save_summary` 一致 |
| D11 | 前端每個項目同時只允許一個進行中的請求；失敗只還原該項目 | 避免連點與交錯的樂觀更新互相覆蓋 |
| D12 | 刪除前用 `window.confirm` | 原生、可鍵盤操作、與既有「刪除會議」一致 |

## 驗證證據

「執行」＝這個沙箱實際跑過並看到結果；「未執行」＝寫好了但這裡跑不了。

| 層 | 項目 | 狀態 |
|---|---|---|
| 後端純規則 | `tests/test_edit_rules.py` 125 個 | 執行，全過 |
| 後端資料層（真 SQLite） | `tests/test_edit_store.py` 75 個：鎖定、交易回滾、狀態守門、跨會議、併發、匯出 | 執行，全過 |
| 後端 API | `tests/test_edit.py` 98 個（另 1 個需真 OpenAPI，略過）。**以 FastAPI 替身分派到真實的路由函式、deps、資料庫** | 執行，全過；**替身不驗證**：路徑綁定、`response_model` 過濾、`status_code=204`、body 解析、OpenAPI 快照 |
| 既有測試迴歸 | `test_migrations`（10）、`test_contract_access`（K3 掃描含新路由檔） | 執行，全過 |
| 既有測試迴歸 | 其餘後端測試（需 pydantic／FastAPI） | **未執行**；風險點與判斷見 [PR1](PR1-editing.md)「風險」 |
| 變異測試 | 故意弄壞狀態守門、鎖定規則、`meeting_id` 限定，測試須變紅 | 執行：後端 36／7／23 個測試變紅；前端 6／1 個變紅；還原後全過 |
| 前端純邏輯 | `rules.test.ts`、`state.test.ts`、`editing.mock.test.ts` 共 65 個，以 vitest 替身＋esbuild 執行 | 執行，全過 |
| 前端 tsc | editing 模組 strict＋`noUnusedLocals`，以最小 React 型別替身 | 執行，無非替身造成的錯誤；**未用真的 `@types/react` 與完整 `npm run build`** |
| 前端元件 | `Editing.test.tsx` 14 個（vitest＋testing-library） | **未執行**（無 jsdom／vitest）；選擇器沿用 E2E 已通過的角色＋名稱 |
| 真瀏覽器 E2E（Mock 後端） | 17 個：真 `ResultPage`、真 slots、載入全部 4 個模組、Chromium | 執行，全過 |
| 真瀏覽器 E2E（全端） | 7 個：Chromium ↔ 真路由函式＋真 SQLite；`reload` 後持久、`is_new`、會議被切到處理中時 409 還原、422、匯出 | 執行，全過 |
| 版面 | 桌面與 375px 截圖檢視；Tailwind 以 v4 函式庫近似編譯（專案是 v3） | 執行；**非真實 CSS 建置** |
| ESLint、`npm run build`、Docker、真 Gemini／ffmpeg | — | **未執行**（M04 不涉及後兩者） |

沙箱工具（替身、runner、E2E 腳本）不在 zip 內；做法與限制見 [PR1](PR1-editing.md)。

## 交接

- **M05（重新生成合併）**：鎖定判斷請用 `edit_rules.is_locked()` 的語意（`edited_by_user=1` 或 `origin='manual'`）。**使用者刪除的 AI 項目沒有「墓碑」**，重新生成後 LLM 可能再產生一次；是否要記錄已刪除項目是 M05 的決定（記在 [issues](issues.md) I-1）。重新生成新增項目時請設 `is_new=1`（M04 會在使用者編輯、勾選、確認後清除它）。
- **M13b**：把日期選擇器登記到 `result.item.extraFields`（M04 為每個既有項目、每個決議渲染一次，樂觀暫存中的項目不渲染），寫入走 `PATCH …/action-items/{id}` 的 `due_date`。
- **M18（分享頁）**：`<ResultPage readOnly>` 會使所有編輯控制項停用並說明原因（已有測試）；不需要另外隱藏。
- **移除 M04**：刪除 `frontend/src/modules/editing/` 回到唯讀畫面；後端端點仍在，且 `routes/items.py` 依賴 `routes/_edit.py`，移除後端需一併還原 `items.py`。
