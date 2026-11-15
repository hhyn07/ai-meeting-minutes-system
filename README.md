# 能交作業的版本(P1)可能很快就能做完
## 考慮P1不要分工，hhyn07做完全程，P2再各自認領

上傳音檔、直接錄音，或貼上逐字稿 → **Gemini 轉成逐字稿（先顯示、可下載）** → Gemini 產生摘要、待辦、決議 → 結果頁與 Markdown 匯出。

和上一版（v0.2）的主要差異：

1. **語音轉文字改用 Gemini API**，移除本機 faster-whisper（不再需要下載 1.5 GB 模型，也不需要 GPU 設定檔）。
2. **逐字稿先輸出**：音檔切成約 10 分鐘一段，每段轉完立刻寫入並顯示在畫面上，隨時可複製、下載 .txt／.srt，不必等整份轉完，更不必等摘要。摘要失敗或中斷時，已轉好的逐字稿仍在。
3. 補齊原計畫 P0 缺的功能：貼上／上傳逐字稿（.txt .srt .vtt）、會議列表與資料編輯、刪除會議與音檔、`keep_audio` 選項。
4. 順帶完成與這次改動直接相關的強化項：資料庫遷移（H-3）、排隊上限（H-1）、key_points 下限（H-2）、Gemini 錯誤分類（H-5）、金鑰檢查（H-6）、日誌不含內容（H-7）、孤兒檔清理（H-4）。

完整規劃、規格差異與驗收清單見 [`docs/P0_重新規劃.md`](docs/P0_重新規劃.md)。

## 隱私（和規格書 v1.0 不同，請注意）

規格書原本寫「音檔在本機轉成文字，不會外送」。**改用 Gemini 後這句不再成立**：音檔（轉成 16 kHz 單聲道 mp3 後，以內嵌方式）會送到 Google Gemini API，逐字稿文字也會送去產生摘要。音檔不會上傳到 Gemini 的 Files 服務，但 Gemini 對請求內容的保留與是否用於改進模型，依你的方案與當時條款而定——使用前請查看官方最新條款，敏感會議不要使用免費方案。介面上的固定提示文字已同步修改。

## 快速啟動（Docker Compose）

```bash
cp .env.example .env
# 編輯 .env，填入 GEMINI_API_KEY（並確認 GEMINI_MODEL 是你的帳號可用的模型）
docker compose up --build
```

- 前端：<http://localhost:8080>　API 文件：<http://localhost:8000/docs>
- `/api/health` 的 `llm_configured` 為 `false` 代表尚未設定金鑰；新增頁也會顯示警告。
- 麥克風錄音需要 `localhost` 或 https；以區網 IP 開 http 時瀏覽器會拒絕錄音，請改用上傳。
- 從 v0.2 升級：資料庫會在啟動時自動遷移，保留既有會議。舊版的 `data` volume 裡殘留的 `models/` 資料夾可手動刪除。

### 先用真實 API 冒煙測試一次

自動化測試全部 mock，**沒有打過真實的 Gemini API**。第一次部署前請用一個短音檔（1～3 分鐘）確認模型名稱、金鑰與時間戳記品質：

```bash
cd backend && pip install -r requirements.txt   # 需另外安裝 ffmpeg
GEMINI_API_KEY=... python scripts/check_gemini.py path/to/short.mp3
```

## 本機開發

```bash
# 後端
cd backend
pip install -r requirements-dev.txt          # 需另外安裝 ffmpeg
DATA_DIR=./data GEMINI_API_KEY=... uvicorn app.main:app --port 8000   # 單一 worker
pytest                                       # 測試（全部 mock）

# 前端
cd frontend
npm install
npm run dev                                  # http://localhost:5173，/api 代理到 :8000
```

## 環境變數

見 `.env.example`。重點：

| 變數 | 預設 | 說明 |
|---|---|---|
| `GEMINI_API_KEY` | 空 | 必填；未設定時音檔輸入會立刻失敗並提示，不會白轉 |
| `GEMINI_MODEL` | `gemini-3.5-flash` | 摘要用。`gemini-2.5-flash` 已公告退場／改道，請依帳號可用模型調整 |
| `GEMINI_STT_MODEL` | 空（同上） | 語音轉文字用，可與摘要模型不同 |
| `GEMINI_TEMPERATURE` | 空 | 空＝模型預設。Gemini 3 系列官方建議不要調低溫度 |
| `STT_CHUNK_MIN` | 10 | 每幾分鐘切一段（1～30）；越小，逐字稿出現得越早、單次失敗損失越小，但呼叫次數越多 |
| `OPENCC_CONFIG` | `s2tw` | 簡繁轉換安全網；`s2twp` 可能改動專有名詞；`off` 關閉 |
| `MAX_QUEUED` | 20 | 排隊上限，超過回 429 `QUEUE_FULL` |

## 處理流程

```
queued ─▶ transcribing ─▶ summarizing ─▶ done
              │  每段完成即寫入 → 前端立即顯示、可下載
              └─▶ transcribed（建立時取消勾選「產生摘要」；之後可按「產生摘要」）
任一階段出錯 ─▶ failed（已轉好的逐字稿保留；重試從中斷的那一段接續，或只重跑摘要）
```

貼上逐字稿的會議不經過 `transcribing`，建立後直接進入摘要（或停在 `transcribed`）。

## 已知限制

- **時間戳記是近似值**：由 Gemini 在每段音訊內估計（MM:SS），不如本機 Whisper 的逐詞時間精準；每段內若模型沒給可用時間，會依字數比例均分。來源時間點擊後請預期有數秒誤差。
- **段與段交界**：固定每 N 分鐘切，交界處的一句話可能被切成兩句。
- **沒有說話者區分**（P0 一律為空；貼上的逐字稿若含「名字：內容」會解析成說話者）。
- 後端必須單一 worker（轉寫鎖、排隊計數都在程序內）。背景任務用 FastAPI BackgroundTasks，量大請改用佇列。
- 轉寫進行中，輪詢回應會帶整份目前的逐字稿（60 分鐘約數十 KB），區網內可接受。
- 沒有登入，知道網址的人都能看到會議，僅限本機或內部展示。
- 前端沒有自動化測試。

## 目錄

```
backend/   FastAPI 後端（app/）、測試（tests/）、真實 API 冒煙腳本（scripts/）
frontend/  React + Vite + TypeScript + Tailwind
docs/      P0 重新規劃與規格差異
docker-compose.yml  .env.example
```
