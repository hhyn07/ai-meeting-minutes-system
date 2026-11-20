# S0-B PR 1：API 拆分、槽位、模組自動載入、Vitest

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0b-slots`（base＝`main`，含 S0-A PR 5a） |
| 性質 | 前端架構；畫面與行為和 v0.3 相同 |
| 動到共用檔 | 是（新增 `slots.ts`、`api/http.ts`、`api/types.ts`；修改 `App.tsx`、`main.tsx`）；S0 的 PR 由 hhyn07 自行審核合併 |

## 1. 做了什麼

### 1.1 `api.ts` → `api/` 資料夾

| 檔案 | 內容 |
|---|---|
| `api/http.ts` | `request()`、`ApiError`、**`addInterceptor()`**（新增：回應不成功時、丟出錯誤前呼叫；M17 用它在 401 時導向登入）、`enc`、`jsonBody` |
| `api/types.ts` | 全部共用型別。新增 `SourceRef`、`TextItem`（K6）、`Health`；`Meeting.template`（PR 5a）；`Summary.key_points` 改為「字串或物件」 |
| `api/meetings.ts` | 基線端點（原 `api.ts` 的函式，以 `git mv` 保留歷史） |
| `api/index.ts` | 重新匯出以上三者，所以既有的 `from "../api"` **一行都不用改** |

模組要加回應欄位時，用 TypeScript 介面合併，不改 `types.ts`（寫在檔頭與 `modules/README.md`）。

### 1.2 槽位（K8）

| 檔案 | 內容 |
|---|---|
| `slots.ts` | `registerSlot(name, item)`、`getSlotItems(name, ctx)`、`SlotMap`（K8 全部 16 個槽位與各自的項目型別）、測試用 `_snapshotSlots`／`_restoreSlots` |
| `components/Slot.tsx` | `<Slot name props>`：依序渲染元件，**每個元件包一層錯誤邊界** |

規則：
- `order` 由小到大，同 order 依 `id`（結果固定，不受登記順序影響）。
- 同一槽位同 `id`：`priority` 高者勝出（覆蓋型槽位，例如 M04 換掉唯讀的待辦區塊）；**同 id 同 priority 在開發模式丟例外**，正式版記錄並保留先登記的。同一個物件重複登記不算衝突。
- `when(ctx)` 回傳 false 不顯示；`when` 出錯視為 false 並記錄。
- 元件渲染出錯只有它自己消失（對應後端 K2「不得拖垮主流程」）。

### 1.3 模組自動載入、基線登記

| 檔案 | 內容 |
|---|---|
| `modules.ts` | `import.meta.glob` 找 `src/modules/*/index.ts(x)`，**底線開頭的資料夾不載入**；依路徑排序逐一載入，某個模組載入時丟例外只略過它 |
| `baseline.ts` | 基線的 `nav.links`（會議列表 100、新增會議 200）與 `routes`（`/`、`/new`、`/meetings/:id`）。不放在 `modules/`，所以模組壞掉不影響基線 |
| `main.tsx` | 先 `registerBaseline()`，再 `await loadModules()`，最後才渲染 |
| `App.tsx` | 導覽列、路由改從槽位讀；畫面與 v0.3 相同 |
| `modules/README.md` | 給模組開發者：資料夾結構、範例、規則 |

### 1.4 其他

- `pages/MeetingResult.tsx`：重點同時接受字串與 `{text}` 物件（只改 1 行）。這讓之後的 S0-A PR 5b（K6）不會讓前端壞掉（S0A-006）。
- `vite-env.d.ts`：`import.meta.glob`／`import.meta.env` 的型別。
- 測試：`vitest.config.ts`（沿用 vite 設定＋jsdom）；`package.json` 新增 `test`、`typecheck` 指令與 `vitest`、`@testing-library/react`、`@testing-library/dom`、`jsdom`；新增 `package-lock.json`。

### 1.5 與規格書的差異

| 規格書 | 實作 | 理由 |
|---|---|---|
| `slots.ts` 提供 `<Slot name=…>` | 登記在 `slots.ts`，元件在 `components/Slot.tsx` | 登記處是純 TypeScript，可以被任何地方匯入而不帶 React 元件；元件需要錯誤邊界（class component） |
| `result.*` 槽位的元件從 `ResultContext` 取資料 | PR 1 先用 props 傳 `{ meeting }`；`ResultContext` 在 PR 2 | PR 1 不動結果頁 |
| `result.jumpHandlers` 項目格式 `{id, order, component}` | `{id, order, handle(src, ctx)}` | 它是「點來源時要做的事」，不是畫面元件 |
| `modules/*/index.ts` 以 `import.meta.glob` 自動載入 | 非 eager、逐一 await | eager 模式下任何一個模組在載入時丟例外，整個前端就起不來；逐一載入才能個別略過 |

## 2. 個別功能檢測

Vitest 4 個檔、22 項：

| 檔案 | 測試 | 內容 |
|---|---|---|
| `slots.test.tsx` | 排序 ×2 | 依 order、同 order 依 id；登記順序不影響結果 |
| | 覆蓋 ×5 | 高 priority 取代基線（位置跟新項目的 order）；低 priority 晚登記不會蓋掉；同 id 同 priority 丟例外；同物件重複登記不算衝突；不同槽位同名 id 互不影響 |
| | when ×1 | false 不顯示；出錯不顯示且不影響其他項目；條件改變後會顯示 |
| | 錯誤隔離 ×2 | 某個元件渲染時丟例外，前後的元件照常顯示；元件收到 Slot 的 props |
| `api/http.test.ts` | ×5 | 成功、204；後端錯誤格式轉 ApiError；nginx 的非 JSON 413、連不上；攔截器在失敗時被呼叫（含 URL 與方法）、成功時不呼叫、取消登記後不再呼叫；攔截器自己出錯不影響原本的錯誤 |
| `modules.test.ts` | ×4 | 模組依路徑排序載入、壞掉的模組被略過、其他模組的登記生效；目前沒有任何模組；基線導覽列與路由和 v0.3 相同且重複登記不重複；模組可插在兩個基線連結之間 |
| `App.test.tsx` | ×3 | 導覽列兩個基線連結；`/`、`/new`、`/meetings/<不存在>`、不存在的網址四種畫面；模組登記的連結與路由會出現（零修改擴充的最小版本） |

### 2.1 測試真的抓得到問題嗎？（破壞測試）

暫時改壞程式、跑完立刻還原：

| 故意弄壞 | 結果 |
|---|---|
| 覆蓋規則改成 priority 低者勝 | 2 項失敗 ✅ |
| 不排序 | 5 項失敗 ✅ |
| 拿掉錯誤邊界 | 1 項失敗 ✅ |
| 模組載入不接例外 | `modules.test.ts` 整個失敗 ✅ |
| 失敗時不呼叫攔截器 | 1 項失敗 ✅ |

### 2.2 實際操作（瀏覽器）

用 `FAKE_LLM=true` 啟動後端（不呼叫 Gemini）＋ Vite 開發伺服器，在瀏覽器走一次：新增會議 → 貼上 10 句逐字稿 → 送出 → 結果頁顯示摘要、3 條待辦、2 條決議 → 勾選一條待辦 → 點來源時間跳到逐字稿分頁並標亮該句 → 從導覽列回列表，顯示「待辦 1/3」。全部正常。主控台只有一個 `/favicon.ico` 404（v0.3 就有，S0B-004）。測試資料已刪除。

### 2.3 結果

| 檢查 | 結果 |
|---|---|
| `npm run typecheck`（`tsc --noEmit`） | ✅ 0 錯誤 |
| `npm test`（Vitest） | ✅ 22 passed |
| `npx vite build` | ✅ 成功 |
| 後端 | 本 PR 沒有改後端 |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 型別檢查：`import.meta.glob`、`import.meta.env` 不存在 | 專案沒有 `vite-env.d.ts`（v0.3 沒用到這兩個） | 新增 `src/vite-env.d.ts` 引用 `vite/client` 型別 | ✅ 已解決 |
| E2 | 型別檢查：`MeetingResult.tsx` 的重點不能當 ReactNode | `Summary.key_points` 改成「字串或物件」後，物件不能直接渲染——**這正是 S0A-006 說的「PR 5b 會讓前端壞掉」**，型別先抓到了 | 改成字串直接顯示、物件顯示 `.text` | ✅ 已解決 |
| E3 | 型別檢查：`<Slot props={{ meeting }}>` 的 props 被推成 `never` | `PropsOf` 用 `ComponentSlot<infer P, unknown>` 比對，但 `when(ctx)` 的參數是逆變的，`unknown` 不相容 | 改成 `infer` 兩個型別參數 | ✅ 已解決 |
| E4 | 第一版 `ComponentSlotName` 用「是否像 ComponentSlot」自動判斷，會把 `routes` 也算進去 | `RouteItem` 也有 `component` 欄位 | 改成明確排除 `nav.links`、`routes`、`result.jumpHandlers` | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 注意 | `main.tsx` 要等所有模組載入完才渲染；模組多時首次畫面會晚一點 | 模組數量少（規格書最多約 20 個），每個只做登記；可以接受。若之後變慢，再改成先渲染基線、模組載入後重新渲染 |
| CR-2 | 注意 | 槽位登記是模組層級的全域狀態 | 和後端 `hooks.py` 相同的取捨；測試用 `_snapshotSlots`／`_restoreSlots` 隔離 |
| CR-3 | 確認 | `App` 在渲染時讀一次槽位，之後登記的項目不會出現 | 所有登記都在渲染前完成（`main.tsx` 的順序）；這是刻意的，避免畫面跳動 |
| CR-4 | 確認 | `http.ts` 的攔截器在「連不上伺服器」時也會被呼叫（`code=NETWORK`、`status=0`） | 刻意的：讓模組可以顯示離線提示；攔截器要自己判斷狀態碼 |
| CR-5 | 確認 | 錯誤訊息與 v0.3 一字不差（`ApiError` 的 code、message 規則照搬） | 由 `http.test.ts` 驗證 |
| CR-6 | 注意 | 前端還沒有 lint 工具（規格書 CI 寫「前端 lint」） | PR 4 決定：先用 `tsc --noEmit`（已開 `strict`、`noUnusedLocals`），是否加 ESLint 再評估 |
| CR-7 | 注意 | `frontend/Dockerfile` 沒有用新的 `package-lock.json` | 記為 [S0B-002](issues.md)，PR 4 處理 |
