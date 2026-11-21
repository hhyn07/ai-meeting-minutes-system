# CI 修復紀錄（M02 合併後前後端測試失敗）

## 觀察到的事實（來自 CI 輸出）
- 後端：`14 failed, 369 passed`；所有失敗的日誌皆為 `摘要失敗 …：TypeError（postprocess.py:33）`，會議狀態變成 `failed`。
- 前端：`2 failed | 69 passed`；`OpenQuestions.test.tsx` 兩個案例報 `Found multiple elements with the role "button" and name "00:20" / "#4"`。

## 根因
| # | 範圍 | 根因 | 類型 |
|---|---|---|---|
| B1 | backend | M02 的 `plugins/open_questions.py` 登記了提示詞規則，使 `postprocess.summarize_single` 對每場會議都以 `llm.summarize(text, participants, rules=rules)` 呼叫；`test_api.py`、`test_core.py`、`test_routes_split.py` 的測試替身仍是 `(text, participants=None)`，不接受 `rules`，丟出 `TypeError`。 | 測試替身與 M02 後的呼叫契約不一致（非產品缺陷） |
| F1 | frontend | demo-done 的決議事項與待確認事項引用同一句（00:20／#4），測試用整頁範圍的 `getByRole` 查詢造成多重匹配。 | 測試查詢範圍過寬（非產品缺陷） |

## 修復
- B1：上述三個測試檔中所有 `summarize` 替身改為 `(text, participants=None, **kw)`，與其他已通過的測試一致。
- F1：`OpenQuestions.test.tsx` 以 `within(screen.getByTestId("open-questions"))` 限縮查詢範圍。
- 產品程式碼未更動：`rules=` 是 `llm.summarize` 的正式參數（K2），契約沒有錯。

## 驗證狀態
- 修復環境無網路，無法安裝依賴，**尚未實際執行測試**；以上為靜態分析結論，需以 CI 重跑確認。
- 預期：後端 14 個失敗案例（皆同一 TypeError 原因）轉綠；前端 2 個案例轉綠。

## 後續建議（技術債）
- 測試替身各檔重複定義，建議在 `tests/helpers.py` 提供統一的 `fake_summarize(output)` 工廠，避免下次擴充 `summarize` 參數時再次漏改。
- 前端 React Router future flag 警告（v7_startTransition、v7_relativeSplatPath）不影響結果，可在 `MemoryRouter`／`BrowserRouter` 加 `future` 屬性消除。
