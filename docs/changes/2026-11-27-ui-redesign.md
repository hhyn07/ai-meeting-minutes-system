# 2026-11-27　UI 重構的契約變更

只有前端外觀與少數 DOM／文案調整，API、資料、槽位名稱都沒有改。

| # | 變更 | 影響 | 處理 |
|---|---|---|---|
| C1 | **`result.topbar` 槽位的位置**：從「標題列上方」改為「標題列下方、分頁上方」 | 音檔播放器（M03）出現在標題下方，捲動時黏在頂端。其他模組若登記到 `result.topbar` 會跟著移動 | `result/ResultPage.tsx` 的檔頭註解已更新；槽位名稱與 props 不變 |
| C2 | Tailwind 主題把 `yellow-100` 覆寫為 `#F7EDCB` | 「來源標亮」仍用 class 名 `bg-yellow-100`（測試以它判斷），但顏色改成與調色盤協調的琥珀。**專案其他地方不要再用 `yellow-100` 表示別的意思** | `tailwind.config.js` 有註解 |
| C3 | `KEPT_ITEMS[0]` 文案：`（顯示 🔒）` → `（標示「已修改」）` | 重新產生對話框的說明；`rules.test` 以 regex 比對，不受影響 | `regenerate/rules.ts` |
| C4 | 刪除會議（列表、結果頁）與刪除音檔，由 `window.confirm` 改為 `ConfirmDialog` | 外觀與對話框一致。**項目層級的刪除（重點、待辦、決議）仍用 `window.confirm`**，因為 `Editing.test` 以 `vi.spyOn(window, "confirm")` 驗證 | 見 issues I-3 |
| C5 | 「🔒」圖示與「新」標籤改為文字標籤「已修改」「新產生」；`data-testid`（`lock-badge`、`new-badge`、`manual-label`）不變 | 畫面文字 | `modules/editing/Badges.tsx` |
| C6 | 失敗訊息：原本直接顯示 `error_message`；現在先顯示白話說明與下一步，原文收在「查看詳細原因」（`<details>`，DOM 內仍存在） | 使用者看到的內容；測試以 `findByText(/HTTP 429/)` 查詢，不受影響 | `result/blocks.tsx`、`modules/regenerate/Banners.tsx` |
| C7 | 新增頁欄位順序：先「會議內容」（來源），再「會議資訊」，再「處理選項」（原本是資訊在前） | 標題預設取自所選檔名，先選檔案才看得到效果 | `pages/NewMeeting.tsx` |
| C8 | 參與者欄位改為標籤輸入；送出前以 `parseNames()` 整理為 `a, b, c` | 與原本相同的字串格式（半形或全形逗號分隔都接受）；結尾多餘的逗號會被清掉 | `components/ParticipantsField.tsx` |
| C9 | 頁面標題 `<title>` 改為 `AI Meeting Records`；加 `theme-color` | 瀏覽器分頁名稱 | `index.html` |
