# M04 PR 1：人工編輯・鎖定

## 做了什麼

見 [README](README.md)「做了什麼」。流程依序：先定架構與測試策略 → 純規則層 → 資料層 → 路由 → 測試（含變異測試）→ 前端純邏輯 → 元件 → Mock → 真瀏覽器 E2E → 全端 E2E → 文件。

## 架構

```
前端 modules/editing/
  index.ts  → 覆蓋 result.summary.sections 的 overview／keyPoints／actions／decisions
  *Section.tsx ── useEditor（樂觀更新、失敗還原、每項一個進行中的請求）
       │ api.ts（fetch）                 rules.ts／state.ts（與後端對應的純邏輯）
       ▼
後端 routes/summary_edit.py、items_edit.py、items.py（PATCH）
       │ 都呼叫
       ▼
     routes/_edit.py        404 → 409 → 422 → 項目 404；例外轉統一錯誤格式
       │ 驗證                          │ 寫入
       ▼                              ▼
 services/edit_rules.py (純)    db/editing.py（BEGIN IMMEDIATE ＋ 重新讀 status）
```

層次刻意切開，是為了讓「業務規則」與「資料一致性」各自能在沒有 FastAPI 的環境測試；框架層（路由裝飾器、body 參數）保持薄。

## 測試策略

- **純規則（test_edit_rules）**：邊界（剛好等於上限、多一個）、型別錯誤、控制字元、Unicode 碼位、未知欄位、鎖定矩陣、錯誤訊息不回顯輸入。
- **資料層（test_edit_store）**：真 SQLite。鎖定、`is_new`、交易回滾（BadSource 後不留半套狀態）、跨會議 id、`AUTOINCREMENT` 不重用 id、狀態守門（5 種狀態 × 7 個寫入）、狀態在檢查後被切換（TOCTOU）、併發。
- **API（test_edit）**：驗收 1～4、7 端點 × 5 狀態 409、404、422 參數化、檢查順序、範圍隔離（K3）、日誌與錯誤訊息不含內容（H-7）、基線 PATCH 相容。
- **前端**：純邏輯單元；Mock 行為；元件；真瀏覽器 E2E（Mock 後端）與全端 E2E。
- **變異測試**：故意弄壞關鍵邏輯，確認測試會變紅（綠燈不等於有效）。

## 錯誤與處理

這些是開發中**實際發生**的，不是事後補寫。

| # | 發現方式 | 問題 | 根因 | 處理 | 回歸測試 |
|---|---|---|---|---|---|
| E1 | `test_edit_rules` | 未知欄位的**名稱**被原樣放進 422 訊息 | 錯誤訊息把使用者輸入的 key 回顯（H-7：訊息與日誌不含使用者內容；key 也是輸入） | 訊息改為只列「可用欄位」，不回顯名稱 | `test_unknown_field_message_lists_allowed_fields_only`、`test_error_messages_never_echo_user_content` |
| E2 | 全瀏覽器 E2E（載入全部模組） | 重點與概要編輯後，Mock 回 409「會議尚未完成」 | `open-questions` 的 Mock 以 `async` 包裝 GET 並回傳 `summary` **複本**；M04 的 Mock 經最上層 GET 取得會議，得到 Promise／複本，改動不會持久。**單獨的單元測試只載入基線 Mock，完全看不到** | 註冊當下擷取基線 GET 處理器（回傳活物件）、處理器改 `async`、找不到基線就不註冊 | `editing.mock.test.ts`「與其他模組的 Mock 共存」2 個 |
| E3 | 截圖檢視 | 375px 手機寬度下表格被擠壓，「確認部署方式」一個字一行 | 表格 `w-full` 在窄容器內被壓縮 | 表格設 `min-w-[36rem]`、在自己的 `overflow-x-auto` 內捲動；編輯表單用 `sticky left-0` 留在可視範圍 | E2E「手機寬度 375px」 |
| E4 | 截圖與測試設計複查 | E3 修完後測試仍綠、畫面卻壞 | 我的斷言把 `.overflow-x-auto` 內的元素一律排除，卻沒驗證容器**真的**會捲動 | 斷言加上前提檢查（容器的 computed `overflow-x` 必須是 `auto`） | 同上 |
| E5 | 我的工具 | 兩個「異常」：`sr-only` 沒作用、音檔滑桿溢出 17px | **沙箱 CSS 編譯工具的 bug**（候選類別擷取把 `className="x"` 整段吞掉，單獨出現的類別全漏）。我一度把滑桿溢出歸咎於 M03 | 修工具後兩者都消失；**撤回對 M03 的懷疑**，並移除測試中對它的豁免 | — |
| E6 | 檢視既有測試（沒有執行環境，靠搜尋） | `test_open_questions_api.py:149` 斷言 `summary` 鍵集合**恰好**三個，會因 `edited_by_user` 在 CI 變紅 | M04 刻意為 `summary` 加鍵 | 更新該斷言並列入契約變更紀錄 | 該測試本身 |

另有三個**測試自己寫錯**、不是產品缺陷：`due_date` 前後空白的容忍（設計如此，測試期望錯）、一個測試忘了帶會議 id、E2E 假設決議 id 固定為 1。

## 變異測試結果

| 弄壞什麼 | 結果 |
|---|---|
| 資料層的 `status != 'done'` 檢查（`_begin`） | 36 個後端測試變紅 |
| `plan_update` 讓所有變更都鎖定 | 後端 7 個、前端 6 個變紅 |
| SQL 不限定 `meeting_id` | 23 個變紅 |
| 路由層不做狀態檢查 | 1 個變紅（其餘被資料層的第二道防線擋住——這是**兩層防護**的證據） |
| Mock 不擋非 done | 1 個變紅 |

## Code review（自審）

審查項目與結論：

- **競態**：狀態檢查與寫入之間的空窗（M05 重新生成切狀態）→ 資料層 `BEGIN IMMEDIATE` 後重驗，有測試。兩個同時到達的 PATCH → 讀、判斷、寫在同一個交易內，有併發測試。前端連點 → 每個 key 一個進行中的請求，E2E 驗證只送一次。
- **SQL 注入**：動態 SQL 只有 `SET` 的欄位名稱，來自程式內建白名單（`writable`），且寫入前再比對一次；使用者輸入只進參數。
- **大量賦值**：`edited_by_user`、`origin`、`source_*`、`id`、`meeting_id` 無法由呼叫端寫入（未知欄位 422；planner 回傳未列管欄位 → `ValueError` 並回滾）。
- **權限邊界**：所有寫入先經 `require_meeting`（K3，範圍外 404）；項目查詢一律帶 `meeting_id`；有測試與變異測試。
- **XSS**：前端全程以 React 文字節點渲染，沒有 `dangerouslySetInnerHTML`；E2E 以 `<img onerror>` 驗證不執行。Markdown 匯出的單行化（D5）有測試。
- **日誌**：新程式不寫日誌；錯誤訊息不回顯輸入；有測試用 `caplog` 確認。
- **效能**：每次編輯一個小交易；`get_result` 多讀 5 個欄位，可忽略。
- **可及性**：全部可用鍵盤操作；錯誤 `role="alert"`；停用原因 `role="note"`；鎖定不只靠圖示（含文字）；焦點在結束編輯後回到「編輯」按鈕；有 E2E。

## 風險（尚未在真環境驗證）

1. **真實 FastAPI 的 HTTP 層**。替身不驗證：`body: dict[str, Any] = Body(...)` 的實際解析、`status_code=204` 搭配 `response_class=Response`、`response_model` 對回應的過濾、OpenAPI 快照。這些都是標準用法，但**沒有執行過**。CI 的 `test_edit.py` 會用真 TestClient 驗證。
2. **既有後端測試套件**（需 pydantic、FastAPI）無法執行。我改了 `schemas.py`、`get_result`、`routes/items.py`，因此逐一搜尋 `tests/` 中對這些形狀的**整份相等**與**鍵集合**斷言：
   - 找到 1 處（E6），已更新。
   - 搜尋條件：`["summary"] ==`、`summary…== {`、`action_items"][n] ==`、`decisions"] ==`、`== {…"is_done"…}`、`set(…)` 搭配 item／decision／summary／result、`.keys()`。其餘命中的都是對**輸入**的 `result = {...}` 賦值或逐鍵索引，不受影響。
   - 這個方法能找到「寫成相等或鍵集合」的斷言，找不到「透過輔助函式間接比較」的；若 CI 有第二處紅燈，最可能是這類。
3. **前端**：`Editing.test.tsx` 未執行；ESLint、真的 `tsc`（含 `@types/react`）、`npm run build` 未執行。editing 模組以最小型別替身通過 strict＋`noUnusedLocals`。
4. **版面**用 Tailwind v4 函式庫近似編譯，專案是 v3；工具類別名稱基本相同，但不是真實建置。

## 沙箱驗證工具（不在 zip 內）

沙箱沒有 pydantic、FastAPI、pytest、vitest、jsdom，也沒有網路。為了仍能實際執行會交付的測試，我寫了：極簡 pytest 替身與 runner；FastAPI／pydantic 替身（記錄路由、假 TestClient 分派到真實路由函式）；vitest 替身加 esbuild 打包；react-router 替身；Tailwind 編譯腳本；Playwright E2E（Chromium 可用）；一個把 `/api/*` 轉接到真實路由函式與 SQLite 的 HTTP 伺服器。**這些是檢測手段，不是交付物，也不能取代 CI。**
