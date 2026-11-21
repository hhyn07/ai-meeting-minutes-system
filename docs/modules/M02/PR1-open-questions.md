# M02 PR 1：待確認事項與重點來源

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-21 |
| 性質 | 新增 M02 自己的檔案（外掛＋服務＋前端模組＋測試），並**修改 8 個共用／基線檔案**（規格書 §5.4 本身就要求擴充 `resolve_sources`、`save_summary`、`export_model.py`、`LLMOutput`；清單與理由見 1.2） |
| 沒有動到 | `hooks.py`、`main.py`、`deps.py`、遷移檔（`summaries.open_questions` 欄位 S0-A 已建好，K1）、`slots.ts`、`api/types.ts`、`mock/` 共用檔 |
| 新增環境變數 | 無（待確認事項上限 5 項是規格固定值，寫成常數 `MAX_OPEN_QUESTIONS`；去重沿用 M01 的 `DEDUP_SIM_THRESHOLD`） |

## 1. 做了什麼

### 1.1 新增檔案

| 檔案 | 內容 |
|---|---|
| `backend/app/services/open_questions.py` | M02 的提示詞規則 `PROMPT_RULE`、`prompt_rule()`；重點與待確認事項各自去重 `dedupe_text_items()`（序號 350） |
| `backend/app/plugins/open_questions.py` | 只登記：`add_prompt_rule`、`add_postprocessor(…, 350)` |
| `backend/tests/test_open_questions.py` | 56 個測試函式（參數化後 64 項）：schema、提示詞、來源回填、去重、儲存、匯出、管線（不需 FastAPI） |
| `backend/tests/test_open_questions_api.py` | 15 個測試：外掛自動載入、驗收 1～4 經由 HTTP、回應形狀、匯出、隔離、日誌（需 FastAPI） |
| `frontend/src/modules/open-questions/` | `index.ts`（登記 `openQuestions`，order 250，`when`＝done 且有項目）、`OpenQuestionsSection.tsx`、`mock.ts`、`OpenQuestions.test.tsx`（12 項） |
| `docs/modules/M02/` | 本文件、README、issues |

### 1.2 修改的既有檔案（共用／基線）

| 檔案 | 改了什麼 | 為什麼 |
|---|---|---|
| `backend/app/schemas.py` | 新增 `LLMTextItem`、`MAX_OPEN_QUESTIONS`；`LLMOutput.key_points` 改為 `list[LLMTextItem]`（1～7，字串自動轉成沒有來源的項目）；新增 `open_questions`（缺漏／null → `[]`、壞項目略過、超過 5 項保留前 5）；`SummaryOut.open_questions` | 規格 §5.4「LLM 輸出 schema」。規格允許新檔 `llm_schema_v2.py` 或擴充 `schemas.py`；`LLMOutput` 被 M01、管線、測試到處引用，另開新模型會有兩套型別，所以選擴充 |
| `backend/app/services/llm.py` | `SYSTEM_PROMPT` 的欄位說明（重點是物件、新增 `open_questions`、規則 4、6）；新增 `resolve_text_sources()` | 提示詞若仍說「字串陣列」會與 response schema 矛盾；來源回填要涵蓋重點與待確認事項 |
| `backend/app/services/postprocess.py` | 序號 100 的 `validate_sources` 也處理 `key_points`、`open_questions` | §5.4「擴充 `resolve_sources` 涵蓋重點與待確認事項（序號 100）」；M01-006 移交 |
| `backend/app/services/pipeline.py` | 摘要存檔時，重點與待確認事項經 `llm.resolve_text_sources()` 回填後傳給 `db.save_summary(…, open_questions=…)` | `out.key_points` 現在是物件，不能再直接丟給資料層 |
| `backend/app/db/summary.py` | `save_summary(…, open_questions=None)`（新增選用參數，既有五個位置參數呼叫不變）；`get_result()` 的 `summary` 多一個 `open_questions`；新增 `_load_list()`：JSON 欄位損毀時視為 `[]` | §5.4「儲存與讀取」；舊會議為 `[]` |
| `backend/app/services/export_model.py` | `load()` 填入 `open_questions`；`as_result()` 以此為準 | K9：新欄位只改這個檔 |
| `backend/app/services/export.py` | Markdown 新增「## 待確認事項」區塊（在重點之後、待辦之前；沒有項目時整個不出現） | §5.4「匯出」 |
| `backend/app/samples/fake_meeting.json` | 重點加 `source_idx`；新增 2 項 `open_questions`（四個清單的索引都在範例逐字稿 0～9 內） | §5.4 驗收 1 需要範例會議涵蓋；M06 示範資料也會用到 |
| `backend/scripts/check_gemini.py` | 摘要後多印重點、待確認事項的數量與「來源無效」數量 | T-1 真實 API 冒煙可一併確認新 schema 被接受（M02-002） |

### 1.3 規則與行為

| 項目 | 行為 |
|---|---|
| LLM 輸出 | `key_points: [{text, source_idx}]` 1～7 項（超出仍是格式錯誤 → 既有的重試 1 次）；`open_questions: [{text, source_idx}]` 0～5 項，**超過 5 項保留前 5 項、不算格式錯誤**；`action_items`、`decisions` 不變 |
| 容錯（待確認事項是選填附加內容，不讓它拖垮摘要） | 缺漏、`null`、單一字串／物件、空白文字、沒有 `text`、型別怪異的項目 → 轉換或略過；先濾掉壞項目再取前 5 項 |
| 文字 | 內部換行壓成空白（避免夾帶「## 標題」破壞 Markdown 匯出版面） |
| 來源（K5） | `source_idx` 不存在 → `null`（序號 100 與 `resolve_text_sources` 雙重檢查，`db.save_summary` 再驗第三次）；`source_sec` 一律由伺服器依該句 `start_sec` 回填（沒有時間戳記的會議為 0.0），不採信模型給的秒數 |
| 提示詞 | `add_prompt_rule`：無法判斷、需之後確認的事項放進 `open_questions`，不要硬歸類為待辦或決議，不重複已列的待辦／決議；重點與待確認事項都要填 `source_idx`；最多 5 項。規則是固定文字，逐字稿仍只出現在「以下是會議逐字稿」之後 |
| 去重（序號 350） | 重點、待確認事項各自去重，沿用 M01 的 `dedupe()` 與門檻（來源相差 ≤ 2、相似度 ≥ `DEDUP_SIM_THRESHOLD`）；**不跨清單**比對 |
| 前端 | 「待確認事項」區塊（order 250）：為空或舊會議不顯示；來源標籤沿用 K5（可跳轉；無來源顯示「來源未確認」；無時間戳記顯示 `#編號`）；純文字渲染 |
| Mock | `npm run dev:mock` 的 `demo-done` 帶 2 項待確認事項（一項有來源、一項沒有）；`demo-long` 保持舊形狀示範舊會議 |
| 匯出 | 待確認事項一律標來源，無法確認寫「（來源未確認）」；重點的標示規則不變 |

## 2. 決定（規格書沒寫或需要選擇的地方）

| # | 決定 | 理由 |
|---|---|---|
| D-1 | `open_questions` 放在 API 的 `summary.open_questions`（不是會議頂層） | 它是 `summaries` 資料表的欄位（K1），與 `key_points` 同層；`SummaryOut` 擴充即可，前端型別以介面合併加在 `Summary` |
| D-2 | `LLMOutput` 的 `open_questions` 用 `Field(default_factory=list)`，不用 `default=[]` | Pydantic v2 不會把 `default_factory` 寫進 JSON schema；部分版本的 Gemini SDK 會因 response schema 含 `default` 而拒絕請求。`LLMOutput.model_json_schema()` 沒有 `default` 由測試守住（M02-002 仍需真實 API 確認） |
| D-3 | 去重用序號 350 | 規格書 K2 保留 100／200／300／400，沒有為 M02 保留序號；350 介於 M01 去重與 M13a 之間且未被占用。`hooks.RESERVED_POSTPROCESS_ORDERS`（說明用字典）未更新，見 M02-008 |
| D-4 | 去重與 M01 共用門檻環境變數，不另設 | 少一個要調的旋鈕；R-7 校正時兩者一起校 |
| D-5 | 重點超出 7 項、少於 1 項仍視為格式錯誤 | 規格只說待確認事項「超過保留前 5、不視為格式錯誤」；重點維持既有 H-2 行為 |
| D-6 | 提示詞的**格式說明**放 `SYSTEM_PROMPT`（基線），**判斷規則**放 `add_prompt_rule`（M02 外掛） | 移除 M02 外掛後，欄位格式不變、只是少了判斷規則與去重；符合 K2 設計 |
| D-7 | 沒有來源的待確認事項顯示「來源未確認」（重點則不顯示） | 待確認事項沒有舊資料問題（舊會議是 `[]`），null 一定是「模型沒給或給錯」，依 K5 標示；重點的舊資料本來就沒有來源，S0-B 已決定不標 |

## 3. 錯誤與處理

| # | 發現的方式 | 問題 | 處理 |
|---|---|---|---|
| E1 | 讀既有測試 | `test_core.py:85` 斷言 `key_points == ["只有一點"]`，schema 改物件後會失敗 | 改成比對 `[k.text for k in …]`（只改這一行） |
| E2 | 讀既有測試 | `test_hooks.py::test_no_rules_means_prompt_identical_to_v03` 要求「沒有規則時提示詞與 v0.3 相同」，但 M02 依規格登記了提示詞規則 → 該測試必失敗 | 該測試開頭改為只留基線規則（`prompt_rules` 清空後只登記 `template_rule`），`isolated_hooks` 會還原；M02 規則另有自己的測試 |
| E3 | 自我檢查測試 | Markdown 版面測試用 `md.count("## 逐字稿") == 1`，但偽造的那行文字本身也含這個字串，count 會是 2 | 改為比對所有以 `## ` 開頭的行必須恰好是五個真正的區塊標題 |
| E4 | 自我檢查測試 | 管線測試的 8 個待確認事項用「待確認事項編號 0…7」，彼此相似度 0.857 ≥ 0.8，會被序號 350 的去重合併，測試會誤失敗 | 改用 8 句彼此不相似的文字，並加一個測試守住「最大相似度 < 0.5」 |
| E5 | 沙箱執行 | 沙箱用的 pydantic 替身把 classmethod 驗證器綁錯，全部測試失敗 | 修正替身（位於交付 zip 之外的暫存資料夾，**不在交付 zip 內**）；不是專案程式的問題 |

## 4. 個別功能檢測：執行了什麼、沒執行什麼

### 4.1 環境限制（重要）

本次開發環境**沒有網路、沒有 pydantic／fastapi／pytest／vitest／jsdom／@types/react**，無法照 CI 的方式執行完整測試。
所以下表分成「實際執行」與「**尚未執行**」，後者必須在 Docker／CI 補跑。

### 4.2 實際執行過

| 檢測 | 方式 | 結果 |
|---|---|---|
| `tests/test_open_questions.py`（schema、提示詞、來源回填、去重、儲存、匯出、管線含 FAKE_LLM 驗收 1、驗收 2、驗收 3、舊資料、日誌衛生） | 沙箱的極簡 pydantic／pytest **替身**＋真實 sqlite 與真實專案程式碼 | **63 通過、0 失敗**；排除 1 項（`model_json_schema()` 沒有 `default`，替身不支援，需真 pydantic） |
| M01 迴歸：`tests/test_validators.py`（M01 的 86 項純函式測試，內部使用新的 `LLMOutput`） | 同上 | **86 通過、0 失敗** → schema 改動沒有弄壞 M01 的去重與驗證 |
| 前端元件：`OpenQuestionsSection` 在 `ResultContext` 內實際渲染 | esbuild 打包真實原始碼＋`react-dom/server` | 12 項斷言全過：標題、來源按鈕 `00:20`、「來源未確認」、HTML 被跳脫（不會產生 `<img>`）、`#4` 標籤、舊會議無項目、空陣列隱藏、非 done 隱藏、不在 ResultContext 內丟明確錯誤 |
| 前端槽位與 Mock 邏輯 | esbuild 打包＋node 執行 | 7 項斷言全過：槽位 id／order 250、舊會議 `when` 為 false、`demo-done` 有 2 項且重複登記不重複包裝、`demo-long` 保持舊形狀、失敗會議不變、不存在的 id 仍是 404 |
| 語法檢查 | `py_compile`（所有新增與修改的 Python 檔） | 通過 |
| 範例資料 | 腳本檢查 `fake_meeting.json` 四個清單的 `source_idx` 全在 0～9 內 | 通過 |

### 4.3 尚未執行（待 Docker／CI）

| 項目 | 原因 | 指令 |
|---|---|---|
| `tests/test_open_questions_api.py`（15 項）與所有需要 FastAPI 的既有測試（含修改過的 `test_hooks.py`、`test_core.py`） | 沒有 fastapi／httpx | `cd backend && python -m pytest -q` |
| `test_response_schema_for_gemini_has_no_default_on_open_questions` | 需要真 pydantic | 同上 |
| 前端 Vitest（`OpenQuestions.test.tsx` 12 項與既有全部）、`tsc --noEmit`、ESLint、`vite build`、零修改擴充驗收 | 沒有 vitest／jsdom／@types／網路 | `cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build && npm run test:zero-mod` |
| 真實 Gemini 冒煙（新 schema 是否被接受、來源編號品質） | 沒有金鑰與網路 | `cd backend && python scripts/check_gemini.py <短音檔>`（會把音檔送到 Gemini） |
| Docker 啟動 | 沒有 Docker | `docker compose up --build` 後以 `FAKE_LLM=true` 貼上逐字稿，確認結果頁有「待確認事項」 |

**替身的限制：** 替身只實作這個專案用到的 pydantic 子集，驗證的是**我寫的資料流與邏輯**，不能證明真 pydantic 的行為完全相同
（例如型別轉換細節、JSON schema）。因此 4.3 的補跑不能省。

## 5. Code review（自我審查）

| # | 嚴重度 | 項目 | 處理 |
|---|---|---|---|
| CR-1 | 高 | 既有測試會被 schema／提示詞變更弄壞（E1、E2） | 已修，見第 3 節 |
| CR-2 | 中 | `open_questions` 若用 `default=[]` 會把 `default` 帶進 response schema，可能被 Gemini SDK 拒絕（整個摘要階段失敗） | 用 `default_factory`＋測試；真實 API 驗證列為 M02-002 |
| CR-3 | 中 | 待確認事項格式怪異不應讓整份摘要失敗（會浪費一次重試甚至整場失敗） | 先濾壞項目、缺漏／null／單一物件都容錯；有測試 |
| CR-4 | 中 | LLM 文字內夾換行與「## 標題」可破壞 Markdown 匯出版面 | `LLMTextItem` 壓成單行；匯出再壓一次（防舊資料與直接寫入）；有測試 |
| CR-5 | 中 | `db.save_summary` 新增參數若破壞既有呼叫 | 新參數放最後且預設 `None`；既有五個位置參數呼叫不變（`test_core`、`test_s0_*` 的呼叫方式都沒改） |
| CR-6 | 中 | 去重可能把「來源相近、說法相似」的不同事項合併 | 沿用 M01 已驗證的邊界（相差 ≤ 2、≥ 0.8）；不跨清單；重點最少保留 1 項；門檻未經校正，見 M02-003 |
| CR-7 | 低 | 資料庫欄位損毀（非 JSON）會讓整份結果讀不出來 | `_load_list()` 視為 `[]`，有 6 種損毀值的測試（順便保護 `key_points`） |
| CR-8 | 低 | H-7 日誌衛生 | M02 新程式不寫任何日誌；測試以 `caplog` 驗證含機密字樣的內容不會出現在日誌 |
| CR-9 | 低 | 前端 XSS | 一律以 React 文字節點渲染，沒有 `dangerouslySetInnerHTML`；有測試 |
| CR-10 | 低 | 效能 | 去重 O(n²)，n ≤ 7；其餘為線性；不增加資料庫查詢次數（沿用 `save_summary` 同一交易） |
| CR-11 | 低 | 重新生成（M05）若呼叫 `save_summary` 時沒帶 `open_questions` 會把它清成 `[]` | 屬 M05 範圍；已記錄 M02-006 |
| CR-12 | 資訊 | 待確認事項截斷保留「模型給的前 5 項」，不是依重要性 | 規格如此；M02-004 |

## 6. 完成定義（規格書 §8.3／附錄 B）對照

| 項目 | 狀態 |
|---|---|
| 只新增本模組檔案（或已標示動到共用檔） | ✅ 動到的 8 個共用檔已在 1.2 逐一列出理由 |
| 沒有直接呼叫 `db.get_meeting(`；沒有自行寫 SQL 讀寫來源欄位 | ✅（M02 只經 `db.save_summary`／`db.get_result`） |
| 可編輯元件遵守 `readOnly`／`processing` | ✅ 不適用（唯讀區塊，沒有任何修改操作） |
| 新增的遷移只動自己的表 | ✅ 沒有新增遷移（欄位 S0-A 已建） |
| 日誌與錯誤訊息不含逐字稿或摘要內容 | ✅ 見 CR-8 |
| 新增欄位已同步到示範資料 | ✅ `fake_meeting.json`、前端 `mock.ts`；M06 的契約測試尚未存在（M02-007） |
| 後端 pytest／前端 Vitest 全綠；契約測試全綠 | 🟡 **尚未在 Docker／CI 確認**（4.3） |
| `docs/STATUS.md` 已更新 | ➡️ 該檔不存在（T-2，沿用 M01-008） |
| 驗收條件逐項勾選 | ✅ 見 README |
