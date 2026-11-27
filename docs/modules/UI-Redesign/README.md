# UI-Redesign　前端 UI/UX 視覺重構

來源：`UI/UX Redesign — AI Meeting Intelligence` 提示詞。狀態：**程式完成；型別檢查、前端測試、ESLint、`npm run build`、真瀏覽器目前都尚未在真環境執行**（沙盒無法連網安裝依賴，見「驗證證據」。請以 CI 為準）。

> 編號說明：本專案規格的 M07 是「模板」功能模組，所以這次工作不叫 M07，目錄名為 `UI-Redesign`。

範圍：只改視覺與互動呈現。**沒有**新增頁面、路由、API、資料欄位、業務邏輯；沒有刪除任何功能、槽位、Mock、Demo、測試。

## 1. 架構決策

| # | 決策 | 理由 |
|---|---|---|
| A1 | 保留 React 18＋TypeScript＋Tailwind 3，不新增任何 npm 套件（字體、圖示都不另外安裝） | 提示詞要求保留架構；也避免沙盒無法安裝套件造成無法驗證 |
| A2 | **頂部導覽**，不用側欄 | 只有 2 個導覽項目，側欄會大量留白。窄螢幕收成「選單」按鈕 |
| A3 | 設計 token 放 `tailwind.config.js`，共用 class（`.btn-*`、`.field`、`.check`、`.badge-*`、`.source-chip`…）放 `src/index.css` 的 `@layer components` | 一處定義、全站一致；元件只寫版面 class |
| A4 | 結果頁是**一份文件**：白色「紙面」（`Paper`）內以細線分隔章節（`Section`），不是一張張卡片 | 提示詞「文件 Workspace，非 Dashboard」 |
| A5 | 共用元件：`Banner`（5 種色調）、`Modal`／`ConfirmDialog`、`SegmentLine`（逐字稿一句）、`tableStyles`（待辦表）、`FilePicker`、`ParticipantsField`、`icons`（內嵌 SVG） | 取代各處各寫各的；`Modal` 是把 M05 `RegenerateDialog` 的焦點陷阱邏輯原樣搬出 |
| A6 | 字體堆疊 `Inter → Noto Sans TC → 系統字體`，**不載入網路字體** | 本產品強調隱私，不應在使用者不知情下連第三方字體服務；有安裝的環境會用到 Inter／Noto，否則用系統字體。若要內嵌字體：`npm i @fontsource/inter @fontsource/noto-sans-tc` 並在 `main.tsx` 匯入 |

## 2. 設計系統

**色彩**（`tailwind.config.js`）

| 用途 | Token | 色值 |
|---|---|---|
| 主色／hover | `primary`／`primary-hover` | `#24364B`／`#1B293A` |
| 背景／表面 | `canvas`／`white` | `#F5F6F8`／`#FFFFFF` |
| 主文字／次文字 | `ink`／`ink-soft` | `#202833`／`#687586` |
| 邊框 | `line`／`line-strong` | `#E3E7EC`／`#CDD4DC` |
| 資訊強調（低飽和藍灰） | `steel-50…800` | 來源標籤、焦點環、選取、播放中 |
| 狀態 | `ok`／`warn`／`bad`／`proc`（各有 `bg`／`border`／`text`／`dot`） | 柔和綠／琥珀／紅／藍，文字與底色對比 ≥ 4.5:1 |

**字級**：頁面標題 26／600；區塊標題 17／600；內文 15（摘要段落 15.5、行高 1.9）；輔助 13；標籤 12。**間距**：區塊上下 32px（`py-8`）、頁面區塊間 24px（`space-y-6`）。**圓角**：6px（控制項）、8px（面板），不用更大的圓角。**陰影**：只有紙面與黏性播放器有極淡的 `shadow-raised`，對話框用 `shadow-pop`。

**元件**

| 元件 | 規則 |
|---|---|
| 按鈕 | `btn-primary`（每個畫面一個主要動作）、`btn-secondary`、`btn-ghost`、`btn-danger`（無外框、紅字）、`btn-icon`；觸控高度 40px，桌面 36px，`btn-sm` 32px |
| 狀態徽章 | 圓點＋文字；處理中的圓點緩慢呼吸（`animate-softpulse`），其餘靜態；`prefers-reduced-motion` 時全部關閉動畫 |
| 提示區塊 `Banner` | `info`／`proc`／`warn`／`danger`／`success`；**role 由呼叫端指定**，Banner 自己不加 |
| 來源標籤 | 有來源＝`source-chip`（小標籤，可點）；未確認＝`source-flag`（虛線琥珀框，**是 `<span>` 不是按鈕**） |
| 已修改／新產生 | `LockBadge`（鎖頭＋「已修改」）、`NewBadge`（「新產生」）；中性／藍灰，不用警示色 |

## 3. 各畫面的設計

| 畫面 | 重點 |
|---|---|
| 導覽 | 品牌標誌＋名稱在 `<nav>` 之外；`新增會議` 為主按鈕；窄螢幕收合；加「跳到主要內容」 |
| 會議列表 | 一列一場的精緻列表；整列可點（連結 `::after` 鋪滿）；狀態欄寬固定，自動刷新時不跳動；載入時骨架列；**空狀態區分**「沒有符合條件」（附「清除篩選」）與「還沒有任何會議」（列出三種建立方式）；刪除改用確認對話框 |
| 新增會議 | 三種來源分頁；音檔有拖放區、已選檔案卡（更換／移除）；錄音有大計時器與完成後的檔案資訊；參與者為標籤輸入（底層仍是逗號字串，送出格式不變）；隱私提示為安靜的資訊區塊，四個重點逐條列出；示範按鈕是次要按鈕 |
| 結果頁標題 | 標題＋狀態＋（示範會議標記）；日期與參與者；操作層級：匯出 Markdown（主）、編輯資料／重新產生（次）、刪除會議（低調紅字） |
| 逐字稿 | 時間 │ 說話者 │ 內容三欄（手機：說話者在上）；說話者只用字重與藍灰色區分，沒有彩色 Badge；標亮＝琥珀底＋左線；播放中＝藍灰底＋深色左線 |
| 播放器 | 黏在畫面頂端的細工具列；播放鈕為深藍圓鈕；手機只留播放／時間／進度 |
| 摘要 | 摘要、重點（實心圓點）、待確認事項（空心圓點）、待辦（表格）、決議（左側細線）；統一的區塊標題與間距 |
| 編輯 | 就地編輯：編輯／刪除圖示平常淡出，hover 或鍵盤聚焦時浮現（觸控裝置一律顯示）；編輯中有框線與「編輯中」提示；新增融入原清單，不用彈窗 |
| 重新產生／驗證 | `Banner`：處理中（藍灰）、失敗（紅，詳細原因收在「查看詳細原因」）、過時（琥珀）、來源未確認過多（琥珀，不用大面積紅色） |
| 失敗 | 白話說明＋下一步（重試）；技術訊息收進 `<details>` |

## 4. 測試契約（重構時不可破壞）

這些是既有測試依賴的 DOM 細節，重構時刻意保留。**改動前請先看對應測試。**

| 契約 | 測試 | 做法 |
|---|---|---|
| 頁面只能有一個 `<nav>`，裡面的 `<a>` 精確為「會議列表」「新增會議」 | `App.test`、`zeroMod.test` | 品牌連結與「跳到主要內容」放在 `<nav>` 外；選單按鈕是 `<button>` |
| 摘要分頁的 `h2` 只能是 摘要／重點／（待確認事項）／待辦事項／決議事項 | `ResultPage.test` | `Banner` 標題用 `<p>`；`Section` 的 `meta` 在 `<h2>` 外；逐字稿區塊標題用 `hideTitle`（sr-only） |
| 常駐 `role="status"` 只有「重新產生中」橫幅；`role="alert"` 只在有錯誤時出現 | `Regenerate.test` | `StatusBadge`、進度條、`Banner` 都不自己加 role |
| 標亮的句子 class 含 `bg-yellow-100`，沒標亮時整頁不得出現 | `ResultPage.test`、`AudioPlayer.test` | 在 Tailwind 把 `yellow-100` 改成協調的琥珀色（見變更 C2） |
| 「播放」鈕 class 不含 `hidden`；倒退／快轉／速度含 `hidden` | `AudioPlayer.test` | 播放鈕 class 避開 `overflow-hidden` 之類字樣 |
| 待辦必須是 `<tbody><tr>`，一項一列；任務文字在 `<tr>` 內 | `Editing.test` | 窄螢幕用 CSS（grid）把 `<tr>` 轉為堆疊版面，不換元素 |
| 來源按鈕的名稱只含時間或句編號（例：`00:12`） | `ResultPage.test` | 圖示 `aria-hidden`、不加其他文字 |
| `匯出 Markdown` 的文字是 `<a>` 的直接文字節點 | `ResultPage.test` | 圖示與文字並排，文字不包 `<span>` |
| 重新產生對話框第一個可聚焦元素是「取消」；焦點先在對話框本身 | `Regenerate.test` | `Modal` 內容最前面不放關閉鈕 |
| 摘要分頁籤的文字精確為「摘要與待辦」 | `ResultPage.test`、`mock.test` | 完成時不加徽章 |
| 按鈕名稱：`送出`、`儲存`、`新增`、`編輯概要`、`刪除重點 1`… | 多個 | 名稱不變；圖示按鈕用 `aria-label` |
| `/這是示範會議/` 與「合成」在同一個文字節點所在元素 | `Demo.test` | `DemoBanner` 內文是單一元素 |
| 列表的狀態篩選是 `<select>`，標籤文字含「狀態」 | `Demo.test` | `<label htmlFor>` ＋ `<select>` |

## 5. 驗證證據

**已觀察到（在沙盒內執行）**

- `esbuild` 對 `frontend/src` 全部 111 個 `.ts`／`.tsx` 做語法轉換：**0 個失敗**。
- `tailwind.config.js` 可被 Node 載入。
- 靜態比對：非測試程式中的 `role="status"`、`<nav>`、`<h2>`、`role="tab"`、`yellow-100` 的出現位置，與上方契約表一致。

**新增的測試（已寫好，尚未執行）**：`src/components/ParticipantsField.test.tsx`（8 項：解析、逗號變標籤、Enter／Backspace／blur、移除、超過上限）、`src/components/SegmentLine.test.ts`（4 項：標亮 class 契約、可點、欄數、說話者偵測）。既有的所有測試檔都沒有修改。

**尚未執行（原因：沙盒關閉網路，`npm ci` 失敗；全域只有 TypeScript 與 esbuild，沒有 `@types/react`、`react-router-dom`、`vitest`、`jsdom`）**

| 項目 | 狀態 |
|---|---|
| `tsc --noEmit`（strict、`noUnusedLocals`） | 未執行。已人工逐檔核對 import 是否都有使用 |
| `vitest`（全部前端測試） | 未執行。契約以人工逐一比對（見上表） |
| `eslint` | 未執行 |
| `npm run build`（含 Tailwind 編譯 `@apply`） | 未執行 |
| 真瀏覽器（版面、RWD、拖放、錄音、播放器黏性） | 未執行 |

**請在有網路的環境執行**

```bash
cd frontend
npm ci
npm run lint && npx tsc --noEmit && npm test && npm run build
VITE_MOCK=1 npm run dev        # 手動檢查，清單見下
```

**手動驗證清單（`VITE_MOCK=1`）**

- [ ] 列表：載入骨架 → 4 筆假資料；篩選「失敗」；篩選到沒有結果時出現「沒有符合條件的會議」＋「清除篩選」；刪除出現確認對話框、Esc 可關閉
- [ ] 列表：寬度 < 640px 時，狀態與待辦進度併成一列、刪除鈕在右上；底部有「新增會議」
- [ ] 新增：三個分頁可切換；拖放 mp3 出現檔案卡；拖放 .txt 到音檔區出現格式錯誤；參與者輸入「小明，」變成標籤、Backspace 退回編輯、Enter 不會送出表單
- [ ] 新增：錄音（需 https 或 localhost）→ 計時、停止、檔案資訊、試聽、重新錄音
- [ ] 結果頁（`demo-done`）：摘要五區塊；點來源 → 切到逐字稿並標亮；勾選待辦；編輯／新增／刪除重點與決議；改過的項目出現「已修改」
- [ ] 結果頁（示範會議）：標題旁「示範會議」、橫幅說明合成音；播放器黏在頂端；點時間戳記從該句播放、播放中的句子有底色
- [ ] 結果頁（`demo-transcribing`）：進度條、逐字稿自動增加；（`demo-failed`）：失敗說明＋「查看詳細原因」＋「重試」
- [ ] 重新產生：對話框第一個焦點在「取消」；Tab 循環；失敗橫幅可「再試一次」
- [ ] 手機寬度（375px）：選單收合／展開；待辦表轉為堆疊；編輯表單不超出螢幕；播放器仍可操作
- [ ] 鍵盤：全程可 Tab 操作；焦點環清楚；開啟「減少動態效果」時沒有呼吸動畫

## 6. 修改的檔案

- 設定：`tailwind.config.js`、`index.html`、`src/index.css`
- 新增（`src/components/`）：`icons.tsx`、`Banner.tsx`、`Modal.tsx`、`ConfirmDialog.tsx`、`SegmentLine.tsx`、`tableStyles.ts`、`FilePicker.tsx`、`ParticipantsField.tsx`
- 重寫外觀（邏輯不變）：`App.tsx`、`pages/MeetingList.tsx`、`pages/NewMeeting.tsx`、`components/{StatusBadge,ProgressBar,ActionTable,PrivacyNotice,Recorder,TranscriptPanel}.tsx`、`result/{ResultPage,Section,SummaryTab,TranscriptTab,EditForm,blocks}.tsx`、`modules/audio/*`、`modules/regenerate/*`、`modules/validation/Banner.tsx`、`modules/open-questions/OpenQuestionsSection.tsx`、`modules/demo/{Parts,LoadDemoButton}.tsx`、`modules/editing/*`
- 未動：`api/`、`slots.ts`、`baseline.ts`、`mock/`、`format.ts`、所有 `*.test.*`、`_example` 模組、後端

契約變更見 [`docs/changes/2026-11-27-ui-redesign.md`](../../changes/2026-11-27-ui-redesign.md)；待解決問題見 [`issues.md`](issues.md)。
