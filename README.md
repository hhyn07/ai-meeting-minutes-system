# AI 會議記錄系統 P0 MVP

依《AI 會議記錄系統 P0 MVP 規格書 v0.2》實作：上傳或瀏覽器錄音 → faster-whisper 本地轉寫（繁體）→ Gemini 摘要／待辦／決議 → 結果頁與 Markdown 匯出。

## 快速啟動（Docker Compose）

```bash
cp .env.example .env
# 編輯 .env，填入 GEMINI_API_KEY
docker compose up --build
```

- 前端：<http://localhost:8080>
- API 文件：<http://localhost:8000/docs>
- 首次啟動 backend 會在背景下載 faster-whisper 模型（large-v3-turbo 約 1.5 GB）到 volume `data`（`/data/models`）。下載期間服務可用，`/api/health` 的 `stt_ready` 為 `false`，會議會停在「排隊中」；容器重建不需重新下載。
- 麥克風錄音需要 `localhost` 或 https；以區網 IP 開 http 時瀏覽器會拒絕錄音，請改用上傳。

### GPU（選用）

```bash
# .env：WHISPER_DEVICE=cuda  WHISPER_COMPUTE_TYPE=float16
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

## 本機開發

```bash
# 後端
cd backend
pip install -r requirements-dev.txt          # 需另外安裝 ffmpeg
DATA_DIR=./data GEMINI_API_KEY=... uvicorn app.main:app --port 8000   # 單一 worker（轉寫鎖是程序內的鎖）
pytest                                       # 測試

# 前端
cd frontend
npm install
npm run dev                                  # http://localhost:5173，/api 代理到 :8000
```

## 環境變數

見 `.env.example`。新增 `OPENCC_CONFIG`（`s2twp` 或 `s2tw`，規格書要求實作時擇一；預設 `s2twp`，請用自己的錄音樣本確認專有名詞沒被改壞，不滿意改 `s2tw`）。`GEMINI_MODEL` 預設 `gemini-2.5-flash`，可依帳號可用模型調整。

## 與規格書的對應與取捨

- 上限以 120 MB、60 分鐘為準（規格書第 13 節已確定），`.env.example` 預設值也一致。
- 後端副檔名白名單為 mp3、m4a、wav 加錄音用的 webm、ogg、mp4；前端檔案選擇器只開放 mp3、m4a、wav。
- MediaRecorder 產生的 webm 常沒有長度資訊，`audio.probe_duration` 在 ffprobe 取不到時會改用 ffmpeg 解碼量測。
- 啟動時被中斷的任務一律標為 failed：`queued`、`transcribing` 的 `failed_stage` 為 `transcribing`，`summarizing` 為 `summarizing`。
- 結果頁只在狀態為 `queued` 時額外查詢 `/api/health`，以顯示「模型載入中」提示。
- 背景任務用 FastAPI BackgroundTasks（threadpool 預設 40 條執行緒），排隊中的會議各占一條；P0 的使用量足夠，量大請改用佇列。

## 目錄

```
backend/   FastAPI 後端（app/）與測試（tests/）
frontend/  React + Vite + TypeScript + Tailwind
docker-compose.yml  docker-compose.gpu.yml  .env.example
```

## 注意

P0 沒有登入與會議列表，知道網址的人都能看到結果，僅限本機或內部展示使用。
