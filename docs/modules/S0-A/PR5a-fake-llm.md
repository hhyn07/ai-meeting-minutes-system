# S0-A PR 5a：FAKE_LLM、generated_at、template 欄位

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0-pr5a`（從合併 S0 PR 1～4 後的 `main` 開出，base＝`main`） |
| 性質 | 新增開發開關與兩個 K1 欄位的寫入；`FAKE_LLM` 預設關閉時行為與之前相同 |
| 動到共用檔 | 是（`main.py`、`schemas.py` 等基線檔案）；S0 的 PR 由 hhyn07 自行審核合併 |

原本的 PR 5 拆成兩半：**5a**（本 PR，不影響前端）與 **5b**（`key_points` 物件形狀 K6，會讓現有前端壞掉，與 S0-B 一起合併，見 [S0A-006](issues.md)）。

## 1. 做了什麼

### 1.1 `FAKE_LLM` 開發開關（規格書 §3.2、§5.1 驗收 5）

| 檔案 | 改動 |
|---|---|
| `config.py` | 新增 `FAKE_LLM`（環境變數，`1／true／yes／on` 為開，預設關）與 `_bool()` |
| `samples/fake_meeting.json` | **新增**：自編的固定內容（10 句逐字稿＋摘要、3 條待辦、2 條決議，`source_idx` 指向這 10 句）。不是任何真實會議 |
| `services/fake_llm.py` | **新增**：讀樣本；`stt_items()`、`summary_output()`（經過同一個 `LLMOutput` schema 驗證）。不匯入 stt／llm，避免循環匯入 |
| `services/stt.py` | `transcribe_chunk()` 開頭：開關開啟時回傳樣本句子，交給既有的 `build_segments()` 依字數均分到這段音訊的時間上 |
| `services/llm.py` | `summarize()` 開頭：開關開啟時回傳樣本摘要 |
| `services/pipeline.py` | `_check_key()`：開關開啟時不檢查金鑰 |
| `routes/health.py` | 回應新增 `fake_llm`；`llm_configured` 仍照實回報金鑰是否設定 |
| `main.py` | 啟動時開關開啟會記一行警告；沒金鑰的警告只在開關關閉時出現 |
| `.env.example` | 新增 `FAKE_LLM=false` 與說明 |

**為什麼放在 `stt.transcribe_chunk`、`llm.summarize` 內部，而不是 pipeline：** 這兩個函式是唯一會呼叫 Gemini 的地方，放在這裡可以保證「開關開啟時一定不會連到 Gemini」；後處理鏈、來源回填、存檔等其餘流程都照真的跑，所以用 FAKE_LLM 測得到的行為和真實情況一致。既有測試以 monkeypatch 取代這兩個函式，不受影響。

### 1.2 `summaries.generated_at`（K1）

`db.save_summary()` 寫入摘要時一併寫 `generated_at`（與 `meetings.updated_at` 用同一個時間）。M05 的「摘要是否過時」會用到。API 回應不變。

### 1.3 `template` 欄位（K1、S0A-009）

| 位置 | 行為 |
|---|---|
| `POST /api/meetings` | 新增表單欄位 `template`；沒填或空白＝`general`；未登記的 id → 422 `VALIDATION_ERROR`（訊息列出可用的 id），**不會建立會議、不會留下音檔** |
| `PATCH /api/meetings/{id}` | `MeetingPatch` 新增 `template`；明確送空字串或 `null` → 422；只改其他欄位時不動 `template` |
| `GET /api/meetings/{id}` | `MeetingOut` 新增 `template`（預設 `general`） |
| `routes/_shared.py` | 新增 `check_template()`，對照 `hooks.register_template` 的登記表 |
| `db/meetings.py` | `create_meeting(template=…)`、`update_meeting_fields(template=…)` |

目前登記表只有基線的 `general`；M07 登記 `weekly`、`project`、`interview` 後即可使用，不需要再改這些檔案。設定的模板會經由 PR 4 的基線 prompt_rule 進到提示詞。

### 1.4 OpenAPI 變化（與 `main` 比對）

只有三處新增，都是刻意的：`POST /api/meetings` 表單多 `template`、`MeetingPatch` 多 `template`、`MeetingOut` 多 `template`。路徑與方法集合不變，`test_contract_openapi_snapshot` 仍通過。`/api/health` 沒有回應模型，`fake_llm` 不會出現在 OpenAPI。

## 2. 個別功能檢測

新增 `tests/test_s0_pr5a.py`（12 項）：

| 區塊 | 測試 | 內容 |
|---|---|---|
| FAKE_LLM | `test_fake_sample_is_valid_and_sources_point_into_sample_transcript` | 樣本通過 `LLMOutput` 驗證，待辦與決議的來源都指向樣本裡存在的句子 |
| | `test_fake_stt_spreads_sample_over_the_chunk` | 回傳樣本句子，時間從該段的 offset 起算、遞增、不超出該段 |
| | `test_fake_never_calls_gemini` | 開關開啟時，把 `gemini.make_client` 換成會報錯的函式，STT 與摘要仍成功（證明沒有連 Gemini） |
| | `test_fake_off_still_requires_key` | 開關關閉、沒金鑰 → 照舊丟 `GeminiError` |
| | `test_health_reports_fake_llm` | `/api/health` 的 `fake_llm` 隨開關變化 |
| | `test_fake_transcript_input_reaches_done_without_key` | 沒金鑰、貼上逐字稿 → `done`，摘要是樣本內容、來源都有效 |
| | **`test_acceptance_5_fake_audio_reaches_done_without_key`** | **§5.1 驗收 5**：沒金鑰、上傳音檔 → `done`；逐字稿是樣本句子；待辦的 `source_sec` 等於該句 `start_sec`（K5）。需要 ffmpeg，本機略過、Docker 內執行 |
| generated_at | `test_generated_at_written_on_summary_and_refreshed_on_resave` | 摘要完成後有 `generated_at`（UTC）；重新存檔會更新 |
| template | `test_template_defaults_to_general` | 沒填、空白 → `general` |
| | `test_template_must_be_registered_on_create` | 未登記 → 422 且沒有建立會議；登記後可用 |
| | `test_template_patch` | PATCH 未登記、空字串、`null` → 422；登記過的可改；只改標題不動 `template` |
| | `test_template_reaches_prompt_rule` | 設定的模板指示確實進到提示詞規則 |

修改既有測試：`test_hooks.py::test_meeting_view_adds_field_without_leaking_db_columns` 從「不應出現在回應」的清單拿掉 `template`——它現在是 `MeetingOut` 宣告的欄位（S0A-009 的目的就是讓它能被讀寫）。其他 5 個資料庫欄位仍然檢查。

### 2.1 測試真的抓得到問題嗎？（破壞測試）

在**暫存目錄的副本**裡故意弄壞，新測試都會失敗：

| 故意弄壞 | 結果 |
|---|---|
| `pipeline._check_key` 不跳過金鑰檢查 | 1 項失敗 ✅ |
| `save_summary` 不寫 `generated_at` | 1 項失敗 ✅ |
| `check_template` 不檢查登記表 | 2 項失敗 ✅ |
| 建立會議時沒把 `template` 存進資料庫 | 2 項失敗 ✅ |

### 2.2 測試結果

| 環境 | 結果 |
|---|---|
| 本機（無 ffmpeg），只跑 `test_s0_pr5a.py`＋`test_hooks.py` | 35 passed、1 skipped（驗收 5 需要 ffmpeg） |
| **Docker（python:3.11-slim＋ffmpeg，FastAPI 0.165.0）全部** | **186 passed、0 failed、0 skipped**（main 的 174＋本 PR 新增 12；驗收 5 在這裡有執行） |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 開工前要先把 S0 PR 合進 `main`，但 `git fetch`／`push` 出現 `Could not resolve host: github.com` | 命令執行環境的網路限制（不是 GitHub 或程式問題）；第一次重試前也遇到一次暫時性的 DNS 失敗 | 改在不受限制的環境執行，重試後成功 | ✅ 已解決 |
| E2 | Docker Desktop 啟動卡住（`initializing Inference manager … remove …dockerInference: The file cannot be accessed by the system`） | 與 [PR1 E4](PR1-routes-split.md) 相同：上一次 Docker 沒有正常關閉，留下 Windows 刪不掉的 socket 檔 | 照 E4：結束 Docker 程序 → 從 WSL 刪掉 4 個殘留 socket → 重啟，約 5 秒就緒。記為 [S0A-012](issues.md) | ✅ 已解決 |
| E3 | 開發中的工作目錄（`a/m02-schema`）有尚未 commit 的 M02 檔案與文件修改，不能直接切到新分支 | — | 不動那個目錄：另開 git worktree 做本 PR；那邊未 commit 的文件修改（分工、prompt.txt）原樣搬到本分支 | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 注意 | `FAKE_LLM` 開啟時，`/api/health` 的 `llm_configured` 仍是 `false`，現有前端會顯示紅色「未設定金鑰」提示（只是提示，不會擋住送出） | 後端照實回報；前端看到 `fake_llm: true` 時改顯示「示範用固定內容」，交給 S0-B → [S0A-014](issues.md) |
| CR-2 | 注意 | 音檔被切成多段時，每一段都回傳同一組樣本句子，逐字稿會重複 | 只供開發；樣本的 `source_idx` 指向第一段的句子，來源仍然有效。寫在 `fake_llm.py` 說明 |
| CR-3 | 確認 | `FAKE_LLM` 與真的金鑰同時設定時，以 `FAKE_LLM` 為準 | 刻意的：開關的目的是「保證不打 API」 |
| CR-4 | 確認 | 開關開啟時 `llm.summarize` 忽略參與者名單與提示詞規則 | 樣本是固定的；規則是否進到提示詞由 `test_template_reaches_prompt_rule`（開關關閉）驗證 |
| CR-5 | 確認 | `template` 的驗證放在建立會議的最前面（存音檔之前） | 驗證失敗不會留下音檔或資料列，由 `test_template_must_be_registered_on_create` 驗證 |
| CR-6 | 確認 | 錯誤訊息裡的模板 id 截到 30 字 | 避免使用者輸入的長字串整段回傳 |
| CR-7 | 確認 | 樣本 JSON 放在 `app/samples/`，Docker 映像以 `COPY app ./app` 會一起帶入；`.dockerignore` 沒有排除 | OK |
| CR-8 | 小 | 既有測試檔 `test_api.py`、`test_core.py` 各有一個未使用的匯入（pyflakes） | 不是本 PR 造成，不在本 PR 修改 |
