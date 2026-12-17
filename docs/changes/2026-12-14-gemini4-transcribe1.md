# 2026-12-14｜相容 Gemini 4 Hydrogen／Gemini Transcribe 1，並讓錯誤印在終端機

## 背景
- 真實模型跑不動，但終端機沒有任何錯誤訊息：失敗原因只寫進資料庫（畫面才看得到），`pipeline.run_meeting` 的 `StageError` 路徑與 `call_with_backoff` 的最終失敗都沒有日誌。
- 專案 README（O-8／T-1）自述真實 Gemini API 從未被實測過；STT 以 `generate_content`＋JSON schema 實作，與 `gemini-transcribe-1`（專用轉寫模型，走 Interactions API、輸出純文字＋逐字標註）不相容。

## 變更
| 檔案 | 內容 |
|---|---|
| `app/services/gemini.py` | 最終失敗與每次重試都印日誌（HTTP 狀態碼、伺服器訊息、模型標籤）；`TypeError`／`AttributeError`／`ImportError`／`ValueError` 不再被當成暫時性錯誤重試（避免白等 50 秒並佔住轉寫鎖），並提示 SDK 版本問題；`generation_kwargs` 支援 `GEMINI_THINKING_LEVEL` |
| `app/services/pipeline.py` | 失敗階段與原因一律 `log.error` |
| `app/services/stt.py` | `gemini-transcribe-*` 走 Files API＋`interactions.create`＋`transcription_config`；`gemini-transcribe-live-*` 明確拒絕；其他模型維持原本 `generate_content`＋JSON |
| `app/services/stt_words.py`（新） | 逐字標註 → 句子與開始秒數（純函式） |
| `app/config.py` | `normalize_model_id`（"Gemini 4 Hydrogen" → `gemini-4-hydrogen`）、`GEMINI_THINKING_LEVEL`、`STT_WORD_TIMESTAMPS`、`STT_LANGUAGE_CODES`、`LOG_LEVEL` |
| `app/main.py` | 啟動時印出實際生效的模型、STT 路徑、SDK 版本、金鑰是否已設定（不印金鑰） |
| `scripts/check_gemini.py` | 先做診斷（版本、模型、各打一個極短請求），所有錯誤完整印出（含原始例外與堆疊） |
| `requirements.txt`／`.env.example` | `google-genai>=2.34.0`；範例改為 `gemini-4-hydrogen`＋`gemini-transcribe-1` |
| `tests/test_stt_words.py`、`tests/test_stt_transcribe1.py`（新） | 解析、模型名稱、重試分類、錯誤日誌、Interactions 路徑（全 mock） |

## 已知限制與未驗證
- **尚未用真實 API 驗證**（撰寫環境無網路與金鑰）。Interactions 呼叫的欄位依官方文件撰寫；請以 `python scripts/check_gemini.py <音檔>` 實測並把結果記錄在這裡。
- `gemini-transcribe-1` 的官方語言清單只有「普通話（簡體）」與「粵語（繁體）」，台灣華語很可能輸出簡體字，依賴既有的 OpenCC（`OPENCC_CONFIG`）轉繁體；詞彙用語（`s2twp`）與專有名詞需實測。
- 官方：開啟逐字時間戳記「可能略降準確度」，且不能與 `custom_vocabulary` 並用，因此目前不送參與者名單作為詞彙提示。
- 官方限制：單次請求音訊上限（一般 1 小時；開逐字時間戳記時文件寫 30 分鐘）遠大於預設的 10 分鐘切段，目前不受影響。
- Hydrogen 預設思考等級為 high，摘要較慢；可設 `GEMINI_THINKING_LEVEL=low`。
- 修改 `requirements.txt` 後 Docker 需 `docker compose build --no-cache backend`，否則會沿用舊套件快取層。
