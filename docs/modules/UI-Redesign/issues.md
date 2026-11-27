# UI-Redesign 待解決問題與改善紀錄

狀態：🔴 阻擋　🟡 該處理　⚪ 低優先　✅ 已處理

| # | 狀態 | 問題 | 位置 | 建議 |
|---|---|---|---|---|
| I-1 | 🟡 | **真實環境尚未執行**：`tsc`、`vitest`、`eslint`、`npm run build`、真瀏覽器（沙盒無法安裝依賴）。尤其 Tailwind 的 `@apply`（元件 class 互相引用）與任意值 class 只能在編譯時確認 | CI | 合併前跑 README 第 5 節的指令；最可能紅燈：`noUnusedLocals`（已人工核對 import）、`index.css` 的 `@apply` |
| I-2 | 🟡 | 待辦表在窄螢幕用 `display:grid` 轉換 `<tr>`，部分瀏覽器／螢幕閱讀器會因此失去表格語意 | `components/tableStyles.ts` | 用 VoiceOver／NVDA 實測；若有問題，窄螢幕改為另一套清單標記（但 `Editing.test` 要求 `tbody tr`，需同步改測試） |
| I-3 | ⚪ | 項目層級刪除（重點、待辦、決議）仍是瀏覽器原生 `window.confirm`，與其他對話框風格不一致 | `modules/editing/*Section.tsx` | `Editing.test` 以 `window.confirm` 驗證。改用 `ConfirmDialog` 時要同步改測試（改點對話框按鈕） |
| I-4 | ⚪ | 編輯／刪除圖示平常淡出，只在 hover 或聚焦時浮現；桌面使用者可能一開始找不到 | `modules/editing/Badges.tsx` | 觀察使用者；若不易發現，把 `reveal` 的 `opacity-0` 改為 `opacity-40` |
| I-5 | ⚪ | 字體只指定堆疊、不內嵌；沒有安裝 Inter／Noto Sans TC 的電腦會用系統字體，中英文字重略有差異 | `tailwind.config.js` | 需要一致外觀時內嵌 `@fontsource`（見 README A6） |
| I-6 | ⚪ | 列表沒有「欄位標題列」（日期、參與者、狀態…），資訊靠位置與標籤辨識 | `pages/MeetingList.tsx` | 目前列數不多、資訊密度低；若列表變長再加 |
| I-7 | ⚪ | Mock 模式的右下角「Mock 資料」徽章仍是舊的琥珀色內聯樣式 | `mock/index.ts` | 只在開發用 Mock 模式出現；測試以 `role="note"` 判斷，不急著改 |
| I-8 | ⚪ | `_example` 範例模組（測試用）仍使用舊的 Tailwind 預設色 | `modules/_example/` | 它只在 `zeroMod.test` 驗證「零修改擴充」，畫面不對使用者開放 |
| I-9 | ⚪ | 沒有深色模式 | 全站 | 提示詞未要求；token 已集中，之後可在 `tailwind.config.js` 加 |
