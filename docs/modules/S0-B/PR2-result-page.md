# S0-B PR 2：拆結果頁、ResultContext、列表與新增頁的槽位

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0b-result`（base＝`main`，含 S0-A PR 5b） |
| 性質 | 前端重構：畫面與 v0.3 相同（差異列在 §1.5），所有區塊改由槽位提供 |
| 動到共用檔 | 是（`slots.ts`、`result/ResultContext.tsx`）；S0 的 PR 由 hhyn07 自行審核合併 |

## 1. 做了什麼

### 1.1 `pages/MeetingResult.tsx`（337 行）拆成 `result/`

| 檔案 | 內容 |
|---|---|
| `ResultContext.tsx` | `ResultContext`、`useResult()`。欄位：`meeting`、`reload()`、`readOnly`、`processing`、`currentSec`／`setCurrentSec`、`seek(sec)`／`setSeeker(fn)`、`jumpTo(src)`、`highlightIdx`、`tab`、`busy`、`run()`、`patchMeeting()`、`health`、`editing` |
| `ResultPage.tsx` | 讀取與 2 秒輪詢、頁面骨架、各槽位的位置、深層連結 `?seg=`、`?tab=`；props `readOnly`、`load`（M18 分享頁用） |
| `blocks.tsx` | 基線區塊元件（原頁面的各段畫面，內容原樣搬來） |
| `baseline.ts` | 把基線區塊登記到槽位（表列見下） |
| `SummaryTab.tsx`、`TranscriptTab.tsx` | 兩個分頁的外框；完成時摘要分頁顯示 `result.summary.sections` |
| `EditForm.tsx`、`Section.tsx` | 編輯表單（原樣搬出）、區塊外框（模組也用它，外觀一致） |

**基線登記（`result/baseline.ts`）：**

| 槽位 | id（order） |
|---|---|
| `result.summary.sections` | overview（100）、keyPoints（200）、actions（300）、decisions（400）；M02 的 openQuestions 用 250 |
| `result.banner` | fakeLlm（50）、status（100，處理中或失敗時；含重試） |
| `result.headerActions` | edit（100）、delete（200）；readOnly 時整個槽位不顯示 |
| `result.exportMenu` | markdown（100） |
| `result.transcript.row` | row（100，覆蓋型） |
| `result.jumpHandlers` | transcript（100，切到逐字稿並標亮） |
| `result.topbar`、`result.transcript.toolbar`、`result.item.extraFields` | 基線沒有內容，只提供位置 |

### 1.2 其他頁面的槽位

| 頁面 | 槽位 | 說明 |
|---|---|---|
| 列表 | `list.filters` | props `{query, setQuery}`：模組設定的查詢參數會帶到 `GET /api/meetings`（後端以 `register_meeting_filter` 處理）。沒有模組時網址與 v0.3 相同 |
| | `list.rowBadges` | 每一列狀態徽章後面，props `{meeting}` |
| | `list.empty` | 空狀態裡，props `{filtered}`（M06「載入示範會議」） |
| 新增 | `new.options` | 選項區，props `{tab, extra, setExtra}`：`setExtra(name, value)` 設定的欄位會一起送到 `POST /api/meetings`（M07 的 `template`） |
| | `new.inputTabs` | 輸入區下方，props 同上 |

### 1.3 `slots.ts` 型別

- `result.jumpHandlers` 的 `handle(src, ctx)` 收到整個 `ResultContext`（M03 用 `ctx.seek()`）。
- 新增 `NewMeetingProps`、`ListFilterProps`；`list.empty` 的 props 為 `{filtered}`。

### 1.4 其他

- `components/TranscriptPanel.tsx`：改用 `useResult()`；句列用 `result.transcript.row`、工具列加上 `result.transcript.toolbar`。
- `components/ActionTable.tsx`：新增 `readOnly`（勾選框停用）。
- `api/meetings.ts`：`createMeeting` 接受 `extra`；`listMeetings` 接受 `extra`，改用 `URLSearchParams`（輸出網址與 v0.3 相同，由測試驗證）。
- `pages/NewMeeting.tsx`：FAKE_LLM 開啟時不顯示「未設定金鑰」（S0B-003）。
- `mock/fixtures.ts`：完成／轉寫中／失敗三種會議的假資料（測試用，PR 3 的 Mock 層也會用）。

### 1.5 與 v0.3 畫面的差異（刻意的）

| 差異 | 理由 |
|---|---|
| 「重點」從「摘要」區塊裡獨立成自己的區塊 | 規格書要求 overview、keyPoints、actions、decisions 是四個獨立區塊，模組才能個別覆蓋或在中間插入 |
| 重點有來源時顯示來源標籤（可點） | K6：PR 5b 起重點是物件；沒有來源（舊會議、目前 v1 的 LLM 輸出）時不顯示 |
| 「連線不穩」提示從進度框裡移到頁面上方 | 進度框在完成狀態不顯示，原本完成後若連線失敗看不到提示 |
| FAKE_LLM 開啟時顯示藍色「開發模式」提示，不顯示「未設定金鑰」 | S0A-014、S0B-003 |
| `.txt`、`.srt` 仍在逐字稿分頁，沒有搬到 `result.exportMenu` | 規格書表格把它們列在 exportMenu 的基線內容，但搬過去會改變使用者熟悉的位置；exportMenu 目前只有 Markdown，M11、M12 加在這裡 |
| 列表頁的狀態篩選沒有做成槽位項目 | 它和分頁、清單載入綁在一起；模組的篩選用 `list.filters` 加在它旁邊 |

## 2. 個別功能檢測

### 2.1 自動化（Vitest，新增 22 項，共 44 項）

`result/ResultPage.test.tsx`（16 項）：

| 區塊 | 內容 |
|---|---|
| 已完成 | 預設摘要分頁、四個區塊依序；重點有來源才有標籤；點待辦來源 → 逐字稿分頁並標亮；勾選待辦送出 PATCH 並更新畫面 |
| 深層連結 | `?seg=3` → 逐字稿分頁、第 3 句標亮；`?tab=transcript`；`seg` 不合法時忽略、不切換分頁 |
| 其他狀態 | 轉寫中（進度、目前的句子、編輯停用）；失敗（原因、重試送出 POST）；找不到；FAKE_LLM 提示 |
| readOnly | 沒有編輯、刪除、重試；勾選框停用 |
| 模組擴充 | 新區塊插在 250、同 id 高 priority 取代 actions；模組元件用 `useResult()`，5 個槽位都會出現；jumpHandlers 在基線之後執行、出錯的處理器不影響其他；句列可被覆蓋 |

`pages/pages.test.tsx`（6 項）：rowBadges（含 when）、filters 的查詢參數加入與移除、empty、沒有模組時網址與 v0.3 相同、new.options 的欄位一起送出、new.inputTabs 拿得到目前的輸入方式。

### 2.2 破壞測試

| 故意弄壞 | 結果 |
|---|---|
| readOnly 時仍顯示 headerActions | 1 項失敗 ✅ |
| `jumpTo` 不呼叫處理器 | 2 項失敗 ✅ |
| 新增頁不送模組欄位 | 1 項失敗 ✅ |
| 重點沒有來源也顯示標籤 | 1 項失敗 ✅ |
| `?seg=` 不檢查格式 | **第一次沒有測試失敗** → 補了「不合法 seg 不切換分頁」的測試，再弄壞一次：1 項失敗 ✅（見 E1） |

### 2.3 實際操作（瀏覽器，FAKE_LLM 後端）

列表（兩場會議、狀態徽章、待辦數）→ 完成的會議（FAKE_LLM 提示、四個區塊、來源未確認與有效來源）→ 只有逐字稿的會議（預設逐字稿分頁、按「產生摘要」後變成完成並出現四個區塊）→ 刪除會議（回到列表、該場消失）。全部正常。PR 1 已實測過的建立、勾選、來源跳轉由自動化測試涵蓋。測試資料已刪除。

### 2.4 結果

| 檢查 | 結果 |
|---|---|
| `tsc --noEmit` | ✅ 0 錯誤 |
| Vitest | ✅ 44 passed |
| `vite build` | ✅ |
| 後端 | 本 PR 沒有改後端 |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 破壞測試：拿掉 `?seg=` 的格式檢查，沒有任何測試失敗 | 原本的測試同時帶了 `tab=transcript`，分頁是被 `tab` 決定的，測不到 `seg` 的影響 | 新增只帶 `?seg=abc` 的測試（應維持預設的摘要分頁）；再弄壞一次確認會失敗 | ✅ 已解決 |
| E2 | 瀏覽器實測時，用命令列 `curl` 建立的測試會議標題變成亂碼 | 測試指令從 Git Bash 送出表單時用了系統字碼頁，不是 UTF-8——**是測試工具的問題，不是系統的問題**；從網頁建立的會議（PR 1 實測）中文正常 | 只影響這次的測試資料，已刪除；之後用網頁或 Python 建立測試資料 | ✅ 說明 |
| E3 | 第一版把 FAKE_LLM 提示的顯示條件放在模組層級的全域變數 | 槽位的 `when` 只拿得到 props，拿不到 context | 改成元件自己讀 `useResult().health`，沒開就回傳 null；不需要全域狀態 | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 確認 | 結果頁的各段畫面是從原檔逐段搬到 `blocks.tsx`，文字、class、確認訊息都沒改 | 由測試與實際操作確認 |
| CR-2 | 注意 | `ResultContext` 的值在每次狀態變化都會重建，所有 `useResult()` 的元件都會重新渲染 | 頁面規模小（數十個元件）；輪詢每 2 秒一次，可以接受。若 M03 的 `currentSec` 每秒更新 4 次造成卡頓，再把它拆成獨立的 context |
| CR-3 | 注意 | 每一句逐字稿都經過 `<Slot>`（含錯誤邊界），60 分鐘會議約 1000 句 | 實測尚未做大量資料；記為 [S0B-005](issues.md)，Mock 層有長逐字稿 fixtures 後量測 |
| CR-4 | 確認 | `jumpTo` 呼叫的處理器拿到的是「點擊當下」的 context（基線已要求切分頁，但 state 尚未更新） | 刻意的，與 React 的 state 更新時機一致；測試有寫明 |
| CR-5 | 確認 | readOnly 時：headerActions 整個不顯示、重試／產生摘要／刪除音檔不顯示、勾選框停用 | 由 readOnly 測試驗證；模組的元件要自己遵守（`useResult().readOnly`），已寫在 `ResultContext.tsx` 檔頭 |
| CR-6 | 確認 | `listMeetings` 改用 `URLSearchParams`，模組參數不能覆蓋 `limit`、`offset`、`status` | 由「沒有模組時網址與 v0.3 相同」與 filters 測試驗證 |
