# v0.3 基線：待解決問題

既有功能（不屬於任何新模組）發現的問題。狀態：🔴 未處理｜🟡 處理中｜🟢 已解決｜➡️ 移交。解決後不刪除，改狀態並寫下處理方式。

| # | 問題 | 狀態 | 預計處理 |
|---|---|---|---|
| BL-001 | 貼上 1～2 MB 的逐字稿回 400，而不是設計的 413（`test_transcript_input_errors` 失敗） | 🟢 | 已修正，見 [BL-001-transcript-size.md](BL-001-transcript-size.md) |
| BL-002 | `requirements.txt` 版本範圍寬（`fastapi>=0.115,<1`），不同環境裝到的 FastAPI／Starlette 行為不同 | 🟡 | 下限已因 BL-001 提高到 0.165；是否完全鎖定版本或加 lock 檔仍待與 B 討論 |
| BL-003 | 前端只檢查「上傳逐字稿檔案」的大小，沒有檢查「貼上的文字」；超過約 6 MB 時會收到框架的 400（不是統一格式） | 🔴 | 前端（B）在送出前檢查貼上文字的 UTF-8 長度 |

## 詳細

### BL-001 逐字稿 1～2 MB 時回 400

- **現象：** `POST /api/meetings` 帶 `transcript_text` 超過 1 MB 時回 400，訊息來自 Starlette，而非專案的 `FILE_TOO_LARGE`／413。
- **原因（已驗證）：** 本機裝到的 Starlette 1.10.0 在 `formparsers.py` 設定每個表單欄位上限 `max_part_size = 1024 * 1024`（1 MB），而 `MAX_TRANSCRIPT_KB` 預設 2048。超過 1 MB 的欄位在進入路由前就被拒絕。
- **影響：** 1～2 MB 的貼上逐字稿無法建立會議（規格允許 2 MB）；錯誤格式也不是專案統一的 `{"error": {...}}`。
- **可能解法（未實作，待評估）：** 讓路由自行解析表單並提高欄位上限；或把 `MAX_TRANSCRIPT_KB` 降到 1024 並同步文件。
- **實際採用：** 只對 `POST /api/meetings` 以 FastAPI 的 `form_limits` 放寬欄位上限到 3 倍（不改 API 形狀、不降規格上限），詳見 [BL-001-transcript-size.md](BL-001-transcript-size.md)。

### BL-002 相依套件版本範圍過寬

- **現象：** 本機 venv 裝到 FastAPI 0.165.0、Starlette 1.10.0，BL-001 與 S0-A PR 1 的 E3 都是新版行為差異。
- **影響：** 兩位成員、CI、Docker 映像可能跑在不同版本上，結果不一致。

## 處理紀錄

### 2026-11-20
- 建立本清單。BL-001 於 S0-A PR 1 的基線測試中發現；BL-002 於 PR 1 code review 中提出。
- BL-001 在 Docker 容器（`python:3.11-slim`，FastAPI 0.165.0／Starlette 1.10.0）內的 `main` 上同樣失敗，確認是既有問題、與 Windows 環境無關；也代表依目前 `requirements.txt` 建出的正式映像同樣有此 bug。
- **BL-001 → 🟢**：以 `form_limits` 修正；新增 6 項測試（拿掉修正會全部失敗）。另外發現 urlencoded 的中文約 350 KB 就會被擋，比原本以為的更嚴重。Docker 全部 140 項通過。
- **BL-002 → 🟡**：`fastapi` 下限提高到 0.165（`form_limits` 需要新版）。
- 新增 **BL-003**（BL-001 code review CR-1）。
