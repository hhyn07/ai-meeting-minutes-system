# 2026-12-14｜修正 Google Dashboard 出現 404：明確指定 Gemini API 版本（v1beta）

## 現象
- Google Dashboard 顯示請求回 404；金鑰已填入。`gemini-4-hydrogen` 與 `gemini-transcribe-1` 兩個 model ID 都是官方存在的正式名稱，名稱沒有寫錯。

## 根因（已重現）
- `app/services/gemini.py` 的 `make_client()` 沒有指定 `api_version`，完全依賴 google-genai 的預設值。
- 預設值因 SDK 大版本而異：**2.34.0 → `v1beta`；3.9.0 → `v1`**（以本機假伺服器擷取實際請求路徑確認）。
- `requirements.txt` 原為 `google-genai>=2.34.0`（無上限）：重新建置環境會裝到 3.x，Files 上傳與 `interactions.create` 改打 `/v1/...`；
  官方 `gemini-transcribe-1` 文件的範例與 REST 網址都是 `v1beta`。
- `gemini.describe()` 把所有 404 都翻成「找不到指定的模型」，把排查方向帶去檢查模型名稱。

## 變更
| 檔案 | 內容 |
|---|---|
| `app/config.py` | 新增 `GEMINI_API_VERSION`（預設 `v1beta`）、`GEMINI_BASE_URL`（代理／測試用，預設空） |
| `app/services/gemini.py` | `make_client()` 一律明確傳入 `api_version`；404 訊息改為列出伺服器訊息、目前 API 版本與可能原因 |
| `requirements.txt` | `google-genai>=2.34.0,<4`（避免下一個大版本悄悄改變預設行為） |
| `scripts/check_gemini.py` | 顯示 API 版本；新增「對 STT 模型實際發 1 秒合成音請求」的診斷步驟（原本只檢查套件，不會發現 404） |
| `.env.example` | 補 `GEMINI_API_VERSION`、`GEMINI_BASE_URL` 說明 |
| `tests/fake_gemini_server.py`（新） | 本機假 Gemini 伺服器，只認 `/v1beta/`，其餘 404 |
| `tests/test_gemini_api_version.py`（新） | 路徑回歸測試：v1beta 全程、事故設定（v1）重現 404、SDK 上限釘住 |
| `tests/test_e2e_fake_gemini.py`（新） | 上傳音檔 → 切段 → transcribe-1 → hydrogen 摘要 → done，真實 SDK 打假伺服器 |

## 驗證結果（觀察到的事實）
- 後端 pytest 1023 項全過：google-genai 3.9.0 與 2.34.0 各跑一次。
- 修正前的設定（`GEMINI_API_VERSION=v1`）在測試中重現 404：3.x 於 `POST /upload/v1/files`、2.x 於 `POST /v1/interactions`。
- 修正後所有請求路徑皆為 `/v1beta/`（Files 上傳／刪除、`interactions`、`generateContent`）。

## 尚未驗證（假設）
- **尚未用真實 Google API 驗證**（無金鑰、環境無法連 Google）。「`/v1/` 在真實服務上回 404」是依官方文件與使用者 Dashboard 現象推論。
- 請在有金鑰的機器執行 `python scripts/check_gemini.py [音檔]`，並把結果補記在這裡。
- 若 Dashboard 仍有 404 且方法是 `GenerateContent`（摘要），請記下 Dashboard 顯示的方法與模型名稱，那會是另一個問題。

## 部署注意
- 修改 `requirements.txt` 後須 `docker compose build --no-cache backend`，並重啟（環境變數 `.env` 改動需重建容器：`docker compose up -d --force-recreate backend`）。
