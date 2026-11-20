# S0-A PR 4：擴充點（K2）、外掛自動載入、匯出模型、相似度

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0-hooks`（疊在 `a/s0-migrations` 上） |
| 性質 | 新增擴充機制；沒有外掛時行為與 v0.3 相同 |
| 動到共用檔 | **是**：新增 `hooks.py`、修改 `main.py`（原規格書 §8.3 需 B 審核；2026-11-20 起改由 hhyn07 自行審核合併） |

## 1. 做了什麼

### 1.1 新增檔案

| 檔案 | 內容 |
|---|---|
| `app/hooks.py` | K2 的 8 個擴充點、錯誤隔離 `_safe()`、`Ctx`、測試用 `snapshot()`／`restore()` |
| `app/baseline.py` | 基線在擴充點上的登記：`general` 模板、`single` 摘要策略、後處理序號 100、模板提示詞規則、Markdown 匯出 |
| `app/plugins/__init__.py` | 外掛目錄（每個模組一個檔、只放登記） |
| `app/exporters/markdown.py` | Markdown 匯出的登記轉接（排版仍在 `services/export.py`，見 §1.4） |
| `app/services/prompt.py` | 收集提示詞規則、組出「本場會議的補充規則」段落 |
| `app/services/postprocess.py` | 後處理序號 100（來源編號驗證）、`single` 策略、摘要階段主流程 |
| `app/services/export_model.py` | `ExportModel`（K9），所有匯出格式的唯一資料來源 |
| `app/services/similarity.py` | `similar(a, b)`：NFKC 正規化、去空白與標點、轉小寫後算 `difflib` ratio |

### 1.2 修改

| 檔案 | 改動 |
|---|---|
| `main.py` | 改為 `create_app()`：基線登記 → `load_plugins()` → 掛載路由 |
| `services/pipeline.py` | 摘要階段改走 `postprocess.summarize()`：策略 → 後處理鏈 → `resolve_sources` |
| `services/llm.py` | `summarize()` 新增選填參數 `rules`，**只有在有規則時才會傳入** |
| `routes/meetings_core.py` | `GET /meetings/{id}` 呼叫 `run_meeting_views`；`GET /meetings` 支援 `register_meeting_filter` |
| `routes/meetings_manage.py` | 刪除會議後呼叫 `run_meeting_deleted` |
| `routes/export_routes.py` | 新增通用端點 `GET /meetings/{id}/export.{ext}`；`/export.md` 改走同一套流程，輸出不變 |
| `db/meetings.py` | `list_meetings()` 新增 `extra`（擴充篩選條件） |
| `schemas.py` | `MeetingOut` 設 `extra="allow"` |

### 1.3 設計決定

| 決定 | 理由 |
|---|---|
| 基線登記放在 `baseline.py`，由 `create_app()` 一定會呼叫，**不放 `plugins/`** | 外掛匯入失敗會被略過，但基線功能不能因此消失 |
| **外掛匯入失敗：記錄日誌並略過**（解決 S0A-004）；路由匯入失敗：服務不啟動 | 選做模組壞掉不應讓服務起不來（規格書 §3.1 第 4 點）；少一組路由則比啟動失敗更難察覺 |
| `GET /meetings/{id}` 只回傳「`MeetingOut` 宣告的欄位＋擴充點新增的欄位」 | `extra="allow"` 如果直接放行，PR 3 加的 `owner_id`、`is_demo` 等資料庫欄位也會漏進回應 |
| 擴充函式出錯時，它加到一半的欄位會被移除 | 避免回應裡出現不完整的資料 |
| `llm.summarize(rules=…)` 只在有規則時才傳入 | 既有測試用 `lambda text, participants=None` 取代 `llm.summarize`；沒有規則時呼叫方式和提示詞都與 v0.3 完全相同 |
| 摘要策略多了選填參數 `when(ctx)` | 規格書只寫 `(name, fn)`，但 M19 需要「逐字稿很長時才換策略」，又不能去改 pipeline。`when` 為真的策略優先，否則用 `single` |
| 後處理同一個序號只能有一個函式 | 規格書保留 100、200、300、400，衝突時在登記當下就報錯，避免默默被覆蓋 |
| 登記是冪等的 | `create_app()` 會被呼叫多次（測試、零修改擴充），同一個函式不會被重複登記 |
| 摘要策略、匯出格式出錯**不**隔離 | 它們就是這個請求本身要做的事：策略出錯由管線標為摘要失敗，匯出出錯回 500 |

### 1.4 與規格書的差異

- **Markdown 排版沒有搬進 `exporters/`**：既有測試直接呼叫 `export.build_markdown()`。為了不改既有測試，排版留在 `services/export.py`，`exporters/markdown.py` 只負責轉接與登記。輸出完全相同，由 `test_export_md_unchanged_through_registry` 驗證。
- **`register_summarize_strategy` 多一個選填的 `when`**（見 §1.3）。
- **模板驗證（S0A-009）還沒做**：`register_template` 已經有了，但在建立與 PATCH 時接受 `template` 欄位會改變 API，留到 PR 5 和 `key_points` 形狀一起處理。

## 2. 個別功能檢測

新增 `tests/test_hooks.py`（24 項）：

| 區塊 | 測試 | 檢測內容 |
|---|---|---|
| similarity | `test_similar_exact_cases` ×5、`test_similar_partial_and_unrelated` | 去空白與標點、全形轉半形、空字串、部分相似、不相關 |
| meeting_view | `test_meeting_view_adds_field_without_leaking_db_columns` | 擴充欄位出現在回應；`owner_id`、`is_demo`、`template`、`series_id`、`transcript_edited_at`、`audio_path` **不會**出現 |
| | `test_failing_meeting_view_is_skipped_and_partial_fields_removed` | 出錯的擴充函式被略過，它加到一半的欄位被移除 |
| meeting_deleted | `test_meeting_deleted_called_and_failure_isolated` | 會收到 meeting_id；另一個出錯的函式不影響刪除（204） |
| postprocessor | `test_postprocessors_run_in_order_and_failures_are_skipped` | 依序號執行、出錯的步驟被略過、結果會往下傳 |
| | `test_postprocessor_order_conflict_rejected_but_same_fn_is_idempotent` | 序號衝突時報錯、同一個函式重複登記不報錯 |
| | `test_baseline_postprocessor_100_clears_unknown_source_idx` | 序號 100：不存在的句編號改為 None |
| prompt_rule | `test_no_rules_means_prompt_identical_to_v03` | **沒有規則時，送給 Gemini 的提示詞與 v0.3 逐字相同** |
| | `test_prompt_rules_and_template_instruction_reach_prompt` | 模板指示與規則有進到提示詞、出錯的規則被略過、規則放在逐字稿之前 |
| strategy | `test_strategy_with_true_when_is_chosen_otherwise_single` | `when` 為真時選它；為假或出錯時退回 `single` |
| exporter | `test_registered_exporter_served_by_generic_endpoint` | 登記的格式可以從通用端點下載（內容、Content-Type、檔名）；未知格式回 404 |
| | `test_export_md_unchanged_through_registry` | `/export.md` 的輸出與直接呼叫 `build_markdown` 完全相同；`/export.MD` 也能用 |
| | `test_export_requires_done` | 會議未完成時回 409 |
| meeting_filter | `test_meeting_filter_param_and_failure_isolation` | 查詢參數生效；出錯的篩選被忽略 |
| **契約** | **`test_contract_hooks_isolated`**（§10.2） | 5 種可隔離的擴充點都登記一個會出錯的函式，建立→摘要→讀取→列表→匯出→刪除仍然正常 |
| 日誌衛生 | `test_hook_errors_logged_without_content` | 擴充點出錯時，日誌有例外類型，**沒有**逐字稿內容（H-7） |
| 外掛 | `test_broken_plugin_is_skipped` | 壞掉的外掛被略過，其他外掛照常載入 |
| **零修改擴充** | **`test_zero_modification_extension`**（§5.1 驗收 2） | 在暫存目錄新增 route＋plugin＋migration 各一個，重新 `create_app()` 後三者都生效；**`app/` 底下所有既有 `.py` 檔的 SHA-256 前後完全相同** |
| 型別 | `test_llm_output_type_is_preserved_through_chain` | 後處理鏈不改變型別 |

### 2.1 測試真的抓得到問題嗎？（破壞測試）

在**暫存目錄的副本**裡故意弄壞程式碼，確認測試會失敗：

| 故意弄壞 | 結果 |
|---|---|
| `GET /meetings/{id}` 改回直接回傳整個 dict（不過濾欄位） | `test_meeting_view_adds_field_without_leaking_db_columns` **失敗** ✅ |
| `_safe()` 改成只接住 `ZeroDivisionError`（等於沒有錯誤隔離） | 4 個隔離相關的測試**失敗** ✅ |

### 2.2 API 變化（OpenAPI 與 v0.3 比對）

只有兩處，都是刻意的：

1. `MeetingOut` 多了 `"additionalProperties": true`。
2. 新增 `GET /api/meetings/{meeting_id}/export.{ext}`。

其他所有端點的路徑、參數、回應都相同。契約測試 `test_contract_openapi_snapshot` 允許新增端點，所以仍然通過。

### 2.3 測試結果

| 環境 | 結果 |
|---|---|
| 本機（無 ffmpeg） | 153 passed、21 failed（21 個都是缺 ffmpeg） |
| **Docker（python:3.11-slim＋ffmpeg）** | **174 passed、0 failed**（PR 3 的 150＋本 PR 新增 24；pytest 本身 16.7 秒） |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 新增通用匯出端點後，PR 1 的 `test_routes_split` 兩項失敗 | 那個測試寫死了每個路由模組「恰好」提供哪些端點，新端點不在清單上 | 在清單加上新端點（這是測試本來就要守住的事：新端點必須有歸屬） | ✅ 已解決 |
| E2 | 做破壞測試時，我寫的還原步驟用了 `git checkout -- <檔案>`，被權限系統擋下 | 那個檔案有**還沒 commit 的 PR 4 改動**，`git checkout --` 會把它們丟掉。是我的腳本寫錯了 | 指令沒有執行，確認工作目錄完好；改成把 `app/`、`tests/` 複製到暫存目錄，只在副本上弄壞與測試 | ✅ 已解決（沒有任何改動遺失） |
| E3 | Docker 完整測試跑超過 400 秒（平常約 1 分鐘），轉到背景執行 | 用 `docker top` 看容器內的程序：容器 03:55 啟動，pytest 到 04:03 才開始。前 8 分鐘都在 `apt-get`／`pip` 下載套件，**是網路慢，不是測試卡住**；pytest 本身只花 16.7 秒 | 等它跑完：174 passed、0 failed。之後若要加速，可以先做一個裝好 ffmpeg 與相依套件的測試映像（記為 [S0A-011](issues.md)） | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 確認 | `register_meeting_filter` 的 SQL 片段會直接拼進查詢 | 片段來自模組程式碼，使用者輸入只會進到參數（`?`），沒有 SQL injection 風險；已寫在 `db.list_meetings` 的 docstring |
| CR-2 | 注意 | `meeting_filter` 出錯時被忽略，結果會比預期「多」 | 照規格書 K2「出錯略過」；篩選不是權限邊界（權限由 `scope` 負責），所以不會造成越權 |
| CR-3 | 確認 | 擴充點的登記狀態是模組全域變數 | 測試用 `snapshot()`／`restore()` 隔離（`test_hooks.py` 每個測試都自動還原） |
| CR-4 | 注意 | `add_meeting_view` 的函式拿到的是完整的會議 dict（含逐字稿），理論上可以修改既有欄位 | 規格書規定唯讀；目前只保證「新增的欄位」能出現在回應，修改既有欄位不會被擋。若要強制唯讀，可以改傳複本——但每次 GET 都要複製整份逐字稿，先不做，記為 [S0A-010](issues.md) |
| CR-5 | 確認 | `llm.summarize` 在函式內 `from .prompt import rules_block` | 為了避免 `llm` ↔ `prompt` ↔ `postprocess` 循環匯入；每次呼叫的成本可以忽略 |
| CR-6 | 確認 | `ExportModel.open_questions` 目前一律是空陣列 | 欄位已經在 PR 3 建好；M02 會補上讀取（K9：新欄位只改 `export_model.py`） |
