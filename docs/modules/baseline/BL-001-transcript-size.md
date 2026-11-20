# BL-001 修正：貼上 1～2 MB 逐字稿回 400

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/bl-001-transcript-size`（疊在 S0-A PR 2 的 `a/s0-db-deps` 上，因為要改的檔案 `routes/meetings_core.py` 是 PR 1 才拆出來的） |
| 性質 | 既有 bug 修正（v0.3 就有，不屬於任何新模組） |
| 動到共用檔 | 否（`routes/meetings_core.py`、`requirements.txt`） |

## 1. 問題與原因

- **規格：** 逐字稿上限 2 MB（v1.0 §P1-1、`MAX_TRANSCRIPT_KB=2048`），超過回 413 `FILE_TOO_LARGE`。
- **現象：** 1～2 MB 的逐字稿回 400，訊息來自框架（`{"detail": "Field exceeded maximum size of 1024KB."}`），不是專案統一格式。
- **原因（看過 Starlette 1.10.0 原始碼確認）：** Starlette 對每個**非檔案**表單欄位預設上限 1 MB（`max_part_size`），請求在進到專案自己的大小檢查前就被擋下。
- **比預期更嚴重的地方：** Starlette 計算的是**送出時編碼後**的位元組數：
  - multipart（前端 `FormData`）：UTF-8 原始位元組，中文每字約 3 bytes。
  - urlencoded：每個非 ASCII 位元組會變成 `%XX`（3 bytes），所以 **350 KB 左右的中文逐字稿就會超過 1 MB** 被擋。

## 2. 修正

| 檔案 | 改動 |
|---|---|
| `routes/meetings_core.py` | `POST /api/meetings` 加上 `form_limits={"max_part_size": TRANSCRIPT_FIELD_LIMIT}`，`TRANSCRIPT_FIELD_LIMIT = 3 × MAX_TRANSCRIPT_KB × 1024 + 1024`。只影響這一個端點 |
| `requirements.txt` | `fastapi>=0.115` → `fastapi>=0.165`：`form_limits` 是新版 FastAPI 的參數，舊版會在啟動時報錯。確切從哪一版開始支援**未查證**，下限設為實際測過的 0.165.0 |

**為什麼是 3 倍：** urlencoded 最壞情況下每個位元組會變成 3 個位元組。放寬到 3 倍，可以確保任何「解碼後不超過 2 MB」的逐字稿都能進到路由，由專案原本的檢查決定要不要回 413。

## 3. 個別功能檢測

新增 `tests/test_bl001_transcript_size.py`：

| 測試 | 內容 | 修正前 | 修正後 |
|---|---|---|---|
| `test_multipart_1_5mb_ascii_transcript_is_accepted` | multipart 1.5 MB 英文 | ❌ 400 | ✅ 201 |
| `test_multipart_just_under_limit_chinese_transcript_is_accepted` | multipart、剛好低於 2 MB 的中文 | ❌ 400 | ✅ 201 |
| `test_urlencoded_chinese_transcript_over_1mb_encoded_is_accepted` | urlencoded、700 KB 中文（編碼後約 2.1 MB） | ❌ 400 | ✅ 201 |
| `test_over_limit_returns_413_in_project_format` ×2 | multipart／urlencoded 各送 2 MB＋1 byte | ❌ 400 | ✅ 413 `FILE_TOO_LARGE` |
| `test_field_limit_covers_worst_case_urlencoding` | 欄位上限 ≥ 3 × 逐字稿上限 | ❌ | ✅ |
| 既有 `test_transcript_input_errors` | 原本失敗的那個測試 | ❌ | ✅ |

- **證明測試真的抓得到這個 bug：** 把修正拿掉再跑，新測試 6 個全部失敗；放回修正後全部通過。
- **OpenAPI：** 與 v0.3 逐位元組相同（`form_limits` 不會出現在 API 文件中）。
- **Docker（python:3.11-slim＋ffmpeg，FastAPI 0.165.0）：140 passed、0 failed。** 這是第一次全部通過。

## 4. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 一開始從 `main` 開分支，`git stash pop` 時 `prompt.txt` 衝突（DU） | `prompt.txt`、`docs/` 只存在 S0-A 的分支上，`main` 沒有；而且要修的路由檔在 `main` 上還是舊的 `meetings.py` | 放棄這個分支，改從 `a/s0-db-deps` 疊上去；stash 內容已完整還原，沒有遺失 | ✅ 已解決 |

## 5. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 注意 | 超過 3 × 上限（約 6 MB）的欄位仍會被框架擋成 400，回應也不是專案統一格式 | 正常使用不會遇到；前端目前只檢查**上傳檔案**的大小，沒有檢查**貼上的文字** → 新增 [BL-003](issues.md)（B 的範圍） |
| CR-2 | 確認 | 欄位上限放寬會讓每個請求最多多佔約 6 MB 記憶體 | 可接受：音檔上傳本來就允許 120 MB，而且是串流寫檔；單一 worker |
| CR-3 | 確認 | `form_limits` 對這個端點的所有非檔案欄位生效（標題、日期、參與者也包含在內） | 這些欄位各自已有長度驗證（例如 `MAX_TITLE_LEN`），不受影響 |
| CR-4 | 注意 | `TRANSCRIPT_FIELD_LIMIT` 在匯入時讀取 `config.MAX_TRANSCRIPT_KB` | 與其他設定一樣，改環境變數後要重啟服務；測試沒有在執行中改這個值 |
| CR-5 | 注意 | `requirements.txt` 下限提高後，本機 venv 是舊版 FastAPI 的人（包括 B）要重新 `pip install -r requirements-dev.txt` | PR 說明會提醒；也算是 BL-002（版本範圍太寬）的部分處理 |
