# M02 待解決問題

狀態：🔴 未處理｜🟡 處理中｜🟢 已解決｜➡️ 移交。解決後不刪除，改狀態並寫下處理方式。

| # | 問題 | 狀態 | 預計處理 |
|---|---|---|---|
| M02-001 | v2 schema 尚未接上管線（需要 S0-A PR 5 的 K6 形狀變更，PR 5 要和 B 約好合併時機） | 🔴 | M02 PR 2 |
| M02-002 | `resolve_text_sources` 與 `llm.resolve_sources` 邏輯重複 | 🔴 | M02 PR 2 合併 |
| M02-003 | `ExportModel.open_questions` 還沒讀資料庫、Markdown 匯出沒有「待確認事項」區塊 | 🔴 | M02 PR 2（K9：只改 `export_model.py`） |

## 處理紀錄

### 2026-11-20
- 建立本清單。
