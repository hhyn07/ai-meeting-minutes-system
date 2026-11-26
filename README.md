# AI 會議記錄系統 規格書 v1.1（功能模組化・雙人版）

| 項目 | 內容 |
|---|---|
| 對應程式碼 | `meeting-notes` v0.3（後端 FastAPI＋SQLite，前端 React＋Vite＋TypeScript＋Tailwind，語音轉文字與摘要皆走 Gemini API） |
| 取代 | 規格書 v1.0 的「版本路線圖（P0–P3）」與「分工、里程碑」章節；v1.0 其餘內容改以本文件的模組卡為準 |
| 讀者 | 兩位開發成員（下稱 **A**、**B**） |
| 分工變更（2026-11-20） | **hhyn07 負責 S0 全部（S0-A、S0-B）；另一位同學負責 M01～M06。** S0 的 PR 由 hhyn07 自行審核合併；另一位同學等 S0 全部完成後才開始 M01～M06。T-1、T-2 與選做模組尚未重新分配；文中其餘標示「A」「B」之處為原規劃，待重新決定 |
| 核心目標 | 把剩餘工作切成**只靠「新增檔案」就能完成的獨立模組**，讓兩人各自從資料表做到畫面，**必須一起開發的時間降到最低** |

---

## 0. 怎麼讀這份文件

1. 先看 **§2 現況基線**，知道 v0.3 已經做了什麼、哪些地方有坑。
2. 看 **§4 模組總覽與關係圖**，理解全貌。
3. 開工前只需要精讀三塊：**§3 接縫與共用契約**（兩人唯一必須共同遵守的東西）、**自己負責的模組卡**（§5、§6）、**§8 協作規則**。
4. 其他人的模組卡只需讀「提供」與「依賴」兩欄。

**符號：** ✅ 已完成｜🔲 未做｜**必做**＝達最低交付線｜**選做 O1/O2/O3**＝依價值排序的候選｜人天＝1 人 6 小時有效工時（估算，供比較負載，請依各自可用時間換算）｜硬依賴＝沒有它做不出來｜軟依賴＝沒有它也能做、能驗收，只是少一項連動。

---

## 1. 產品概述與範圍

**定位：** 上傳音檔、直接錄音或貼上逐字稿 → 逐字稿先產出（可複製、下載）→ 摘要、待辦、決議 → 每一條結論都能點回逐字稿原句（有音檔時可聽原音）→ 人工可校正且重新生成不會洗掉人工修改。

**和「把逐字稿直接丟給 LLM」的差別（差異化賣點）：** ① 每條結論可追溯到原句與原音；② 人工修改受保護，重新生成採合併而非覆蓋；③ 來源、負責人、期限經伺服器端驗證，寧缺勿濫。

**使用者：** 學生團隊與小型團隊，單人或少數人使用，主要為本機或內部展示。

**範圍外（所有版本皆不做）：** 即時多人協作編輯、影像處理、行動 App、付費與計費、對外公開的多租戶服務。

**隱私（與 v1.0 不同，必須照此為準）：** 使用 Gemini 後，**音檔（轉成 16 kHz 單聲道 mp3 後內嵌）與逐字稿文字都會送到 Google Gemini API**。Gemini 對請求內容的保留與是否用於改進模型，依方案與當時條款而定，使用前請查看官方最新條款，敏感會議不要使用免費方案。需要資料不外送者，見選做 **M21 STT 轉接層**（本機語音轉文字）；摘要階段仍會送出文字。介面須固定顯示隱私提示（✅ 已有）。

---

## 2. 現況基線（v0.3，所有新模組的起點）

### 2.1 已完成

| 能力 | v1.0 編號 | 位置 |
|---|---|---|
| 音檔上傳／錄音、驗證（格式、大小、長度、空檔、損毀） | P0 | `routes/meetings.py`、`services/audio.py`、`Recorder.tsx` |
| Gemini 逐段轉寫，逐字稿先輸出、可下載 .txt／.srt，失敗從中斷段接續 | P0（改） | `services/stt.py`、`pipeline.py` |
| 貼上／上傳逐字稿（.txt .srt .vtt、說話者前綴規則） | P1-1 | `services/transcript_import.py` |
| 會議列表（分頁、狀態篩選）、基本資料編輯 | P1-2 | `routes/meetings.py`、`MeetingList.tsx` |
| 刪除會議／音檔、`keep_audio` | P1-3 | 同上 |
| 摘要、待辦、決議（結構化輸出）、`source_idx` 由伺服器回填 `source_sec`、參與者名單帶入提示詞 | P1-4（部分） | `services/llm.py` |
| 點來源標籤跳到逐字稿並標亮（不含音檔播放） | P1-5（部分） | `MeetingResult.tsx` |
| 排隊上限、key_points 下限 1、遷移機制、孤兒檔清理、Gemini 錯誤分類、金鑰檢查、日誌衛生 | H-1 到 H-7 | `db.py`、`gemini.py`、`maintenance.py` |
| 待辦勾選完成、Markdown 匯出、`/api/health` | P0 | — |
| 後端 62 個測試函式（全 mock，部分參數化） | — | `backend/tests/` |

### 2.2 尚未完成（本文件要切成模組的範圍）

P1-4 其餘（待確認事項、語意驗證）、P1-5 其餘（音檔串流與播放）、P1-6（人工編輯與重新生成）、P1-7、P1-8、P1-9、P1-10、P1-11、P1-12；P2-1 到 P2-6；P3-5（改寫，見 M21）。P3 其餘延後（§7）。

### 2.3 從程式碼讀到、會影響設計的事實

| # | 觀察 | 影響 |
|---|---|---|
| O-1 | `routes/meetings.py`（341 行）、`db.py`（434 行）、`MeetingResult.tsx`（337 行）、`api.ts`（131 行）各自是單一大檔，幾乎所有新功能都會碰到 | 兩人會在這些檔案上衝突。**先做接縫重構（S0）**，之後功能只新增檔案 |
| O-2 | 遷移用 `PRAGMA user_version` 加上寫死的函式清單（目前 2 步） | 兩人同時加遷移會搶版本號。改為「命名遷移」（見 §3.2） |
| O-3 | `pipeline.prepare_retry()` 會 `clear_summary()`；`repair_interrupted()` 會把被中斷的 `summarizing` 改成 `failed` | **資料遺失風險（R-1）：** 有了人工編輯後，「重新生成被重啟中斷 → 按重試」會把人工內容整批清掉。M05 必須修正 |
| O-4 | `GET /meetings/{id}` 只有 `status == done` 才回傳摘要結果 | 重新生成期間狀態為 `summarizing`，畫面上的既有結果會消失。M05 必須修正 |
| O-5 | `source_sec` 以 -1 存放「來源未確認」（欄位 NOT NULL），由 `_src()` 轉成 `null` | 新模組**不得**自己寫 SQL 讀寫來源欄位，一律走 `db` 層函式（契約 K5） |
| O-6 | `key_points` 在資料庫、API、前端、匯出都是字串陣列 | 要附來源就得改成物件。此變動橫跨前後端，**集中在 S0 一次做完**（契約 K6），否則 M02、M04 會互相卡住 |
| O-7 | 取得會議的邏輯在 `routes/meetings.py::_require()`，列表與查詢沒有「擁有者範圍」概念 | 之後要加登入會動到所有端點。S0 先立 `deps.require_meeting()` 與 `scope`（契約 K3） |
| O-8 | README 自述：真實 Gemini API 從未被打過（測試全 mock）；`GEMINI_MODEL` 預設 `gemini-3.5-flash`、時間戳記為近似值 | 排入 **T-1 真實 API 冒煙**；並把驗收中「來源跳轉誤差 1 秒」改寫為「播放起點＝該句 `start_sec`」（模型時間戳記本身有數秒誤差，是已知限制） |
| O-9 | 前端沒有自動化測試；API 呼叫集中在 `api.ts` | S0-B 建立 mock 與 Vitest 基礎，讓前端模組不依賴後端就能開發與測試 |
| O-10 | 單一 worker、`BackgroundTasks`、程序內轉寫鎖 | 新的背景工作（重新生成、說話者區分）沿用同一模式，不引入佇列系統 |

### 2.4 v1.0 項目 → 本文件模組對照

| v1.0 | 狀態 | 本文件 |
|---|---|---|
| P1-1、P1-2、P1-3、H-1～H-7 | ✅ | 基線 |
| P1-4 | 部分 | S0-A（`key_points` 形狀）、M01（語意驗證）、M02（待確認事項） |
| P1-5 | 部分 | M03 |
| P1-6 | ✅（待 CI） | M04（編輯）＋M05（重新生成與合併；程式與測試完成，真實 FastAPI／vitest 尚未執行，見 `docs/modules/M05/`） |
| P1-7 | 🔲 | M08 |
| P1-8 | 🔲 | M07 |
| P1-9 | 🔲 | M11（Word）、M12（PDF） |
| P1-10 | 🔲 | M17 |
| P1-11 | ✅（待 CI） | M06（示範模式；程式與測試完成，真實 FastAPI／vitest 尚未執行，見 `docs/modules/M06/`） |
| P1-12 | 🔲 | M19 |
| P2-1 | 🔲 | M09 |
| P2-2 | 🔲 | M10（看板）、M13a／M13b（期限） |
| P2-3 | 🔲 | M14（CLI）、M15（面板） |
| P2-4 | 🔲 | M16 |
| P2-5 | 🔲 | M18 |
| P2-6 | 🔲 | M20 |
| P3-5 | 🔲 | M21（改寫：預設已是雲端，補「本機」選項） |
| P3 其餘 | 💡 | §7 延後 |

---

## 3. 接縫與共用契約（兩人唯一必須共同遵守的東西）

### 3.1 設計原則

1. **加法式擴充。** 新模組只**新增**檔案：`routes/<模組>.py`、`services/<模組>.py`、`plugins/<模組>.py`、`migrations/<日期>_<模組>.py`、`tests/test_<模組>.py`、`frontend/src/modules/<模組>/`。不修改別人的檔案。
2. **共用的東西少而固定。** 凡是兩個以上模組會讀寫的資料欄位、擴充點、狀態語意，一律在 S0 一次定案（本節 K1–K10）。之後要改，走「契約變更」流程（§8.3）。
3. **每個模組可單獨開發、單獨驗收。** 後端用 mock LLM／fixtures，前端用 mock API，不需要等對方。
4. **做不完可以整個丟掉。** 選做模組移除後（刪掉它的檔案）系統仍可運作。
5. **不過度設計。** 只提供 K8 列出的前端槽位與 K2 列出的後端擴充點；需要新增時由需求方提出、S0 負責人審核。

### 3.2 S0-A 後端接縫（hhyn07 負責，詳見 §5.1）

**目標目錄（變動處標 ★）**

```
backend/app/
  main.py            ★ 自動掛載 routes/*.py 的 router，自動匯入 plugins/*.py
  deps.py            ★ require_meeting()、scope()（K3）
  hooks.py           ★ 擴充點登記處（K2）
  config.py errors.py utils.py
  db/                ★ 由單一 db.py 拆開；__init__.py 重新匯出舊函式名稱，既有 import 不用改
    core.py          連線、命名遷移執行器
    meetings.py  transcript.py  summary.py  items.py
  migrations/        ★ 命名遷移（檔名：<yyyymmdd>_<模組>.py）
    legacy_001_p0_baseline.py  legacy_002_transcript_first.py   （沿用 user_version 1、2）
    20261116_000_s0_shared_columns.py                                 （K1，共用欄位）
  routes/            ★ 拆成 meetings_core / meetings_manage / pipeline_ctl / items / export_routes / health
  plugins/           ★ 每個模組一個註冊入口（只註冊，不放邏輯）
  services/          既有檔案＋ prompt.py ★、postprocess.py ★、export_model.py ★、similarity.py ★、exporters/ ★
```

**命名遷移：** 新增資料表 `schema_migrations(name TEXT PRIMARY KEY, applied_at TEXT)`。啟動時：若 `user_version` ≥ 2 視為 legacy 已套用；其後依檔名排序（S0 的共用欄位遷移檔名以 `000` 開頭，永遠最先），逐一在**獨立交易**內執行尚未記錄的遷移，失敗整步回滾並中止啟動。規則：**模組遷移只能建立自己的資料表或欄位／索引／觸發器，不得更動其他模組的資料表**；共用欄位只在 S0 遷移內建立（K1）。

**FAKE_LLM 開發開關：** `FAKE_LLM=true` 時 STT 與摘要回傳 `samples/` 內的固定內容（含來源編號、待辦、決議），不需金鑰即可走完「音檔→逐字稿→摘要」。僅供開發與示範，`/api/health` 會顯示 `fake_llm: true`。

**DEMO_MODE 示範模式（M06）：** `DEMO_MODE=true` 時，列表空狀態與新增頁出現「載入示範會議」，一鍵載入一場內建的自編會議（含音檔），不呼叫 Gemini、不需金鑰。程式預設 `false`，`.env.example` 預設 `true`；**對外部署務必設為 `false`**（`POST /api/demo` 沒有驗證）。

### 3.3 S0-B 前端接縫（hhyn07 負責，詳見 §5.2）

```
frontend/src/
  api/http.ts        ★ request()、ApiError、addInterceptor()（供 401 導向等）
  api/types.ts       ★ Meeting 等型別（模組以 TypeScript 介面合併擴充，不改此檔）
  slots.ts           ★ 槽位登記與 <Slot name=…>（K8）
  result/            ★ 由 MeetingResult.tsx 拆出：ResultPage、ResultContext、SummaryTab、TranscriptTab 與基線區塊
  mock/              ★ fetch 攔截層、共用 fixtures（done／轉寫中／failed 三種會議）
  modules/<模組>/    index.ts（以 import.meta.glob 自動載入，不必改任何共用檔）、api.ts、mock.ts、*.tsx
```

### 3.4 共用契約

> 這十條是兩人**必須共同遵守**的全部內容。凡不在此列的，都是模組私有，owner 自行決定。

#### K1 共用欄位（S0-A 在 `20261116_000_s0_shared_columns` 一次建好）

| 表 | 欄位 | 型別與預設 | 寫入者 | 讀取者 |
|---|---|---|---|---|
| meetings | `template` | TEXT NOT NULL DEFAULT 'general' | 建立與 PATCH（基線，驗證對照模板登記表，初始只有 `general`） | M05、M07 |
| meetings | `is_demo` | INTEGER NOT NULL DEFAULT 0 | M06 | 列表 |
| meetings | `transcript_edited_at` | TEXT NULL | M08 | M05（過時判斷） |
| meetings | `owner_id` | INTEGER NULL | M17 | 全部（經 `scope`） |
| meetings | `series_id` | INTEGER NULL | M16 | 列表篩選 |
| transcript_segments | `edited` | INTEGER NOT NULL DEFAULT 0 | M08 | 逐字稿 UI |
| transcript_segments | `original_text` | TEXT NULL | M08 | M08 |
| summaries | `open_questions` | TEXT NOT NULL DEFAULT '[]'（JSON 物件陣列，K6） | 生成（M02）、M05 | UI、匯出 |
| summaries | `edited_by_user` | INTEGER NOT NULL DEFAULT 0 | M04 | M05 |
| summaries | `generated_at` | TEXT NULL | 基線首次生成（S0-A 補上）、M05 | M05（`NULL`＝未知，視為不過時） |
| action_items、decisions | `edited_by_user` | INTEGER NOT NULL DEFAULT 0 | M04 | M05 |
| action_items、decisions | `is_new` | INTEGER NOT NULL DEFAULT 0 | M05 設 1；M04 清除 | UI |
| action_items、decisions | `origin` | TEXT NOT NULL DEFAULT 'ai'（`ai`｜`manual`） | M04（手動新增＝`manual`） | M05 |
| action_items | `due_date` | TEXT NULL（YYYY-MM-DD） | M13a、M04（欄位驗證，UI 由 M13b 提供） | M10、M13b |

#### K2 後端擴充點（`app/hooks.py`）

| 名稱 | 簽章（概念） | 用途與規則 |
|---|---|---|
| `add_meeting_view(fn)` | `fn(meeting: dict) -> None` | 在 `GET /meetings/{id}` 回應加欄位（例如 `summary_stale`、`unverified_ratio`）。**唯讀、不可有副作用**；`MeetingOut` 設 `extra="allow"` |
| `add_meeting_deleted(fn)` | `fn(meeting_id: str) -> None` | 刪除會議時清理私有資源（檔案、外部資料）。資料庫資料靠外鍵級聯 |
| `add_postprocessor(fn, order)` | `fn(out: LLMOutput, ctx: Ctx) -> LLMOutput` | 摘要後處理鏈。保留序號：100 來源回填（基線）、200 負責人與期限驗證、300 去重、400 `due_date`（M13a） |
| `add_prompt_rule(fn)` | `fn(ctx: Ctx) -> str \| None` | 附加到提示詞的片語（模板指示、會議日期等） |
| `register_summarize_strategy(name, fn)` | `fn(segments, ctx) -> LLMOutput` | 預設 `single`；M19 註冊 `chunked` |
| `register_template(id, name, description, instruction)` | — | 模板登記（K1 `template` 的驗證來源） |
| `register_exporter(ext, media_type, builder)` | `builder(model: ExportModel, opts) -> bytes` | 匯出格式。S0-A 提供通用端點 `GET /meetings/{id}/export.{ext}`，`/export.md` 維持可用 |
| `register_meeting_filter(param, fn)` | `fn(value) -> (sql_fragment, params)` | 讓列表端點接受額外查詢參數（M16 的 `tag`、`series`） |

所有擴充點的呼叫都以 try/except 包住：模組出錯只記錄日誌（不含逐字稿或摘要內容，H-7）並略過，**不得拖垮主流程**。

#### K3 取得會議與範圍

- 所有端點取得會議**只能**用 `deps.require_meeting(meeting_id, idle=False)`（`idle=True` 時處理中回 409）。找不到或不屬於目前範圍一律 404。
- 所有跨會議查詢（列表、搜尋、待辦看板）必須帶 `scope`（`deps.scope()`，目前永遠回傳「不限」；M17 啟用後回傳 `owner_id`）。
- 契約測試：掃描 `routes/` 與 `plugins/`，出現 `db.get_meeting(` 直接呼叫即失敗（`deps.py` 除外）。**因此 M17 登入可以最後做，而不用回頭改任何模組。**

#### K4 鎖定語意（M04 寫、M05 讀）

`edited_by_user = 1` 或 `origin = 'manual'` ＝ **鎖定**。待辦的 `is_done`、`is_new` 變更**不算**內容修改，不造成鎖定。`is_new = 1` 於使用者勾選、編輯或明確「確認」後清為 0。

#### K5 來源參照語意

`source_idx`（逐字稿句編號）為主；`source_sec` 一律由伺服器依該句 `start_sec` 回填，不採信 LLM 給的秒數。`null`＝「來源未確認」（資料庫內部 -1 的細節不外洩，只能經 `db` 層函式讀寫）。`origin = 'manual'` 的項目沒有來源，UI 顯示「手動新增」而不是「來源未確認」。無時間戳記的會議（`has_timestamps = false`）來源一律以 `#編號` 呈現，不顯示 `mm:ss`。

#### K6 文字項目形狀（S0-A 一次改完，含舊資料轉接）

```json
"key_points":     [{ "text": "重點", "source_idx": 12, "source_sec": 340.5 }],
"open_questions": [{ "text": "待確認事項", "source_idx": 27, "source_sec": 801.0 }]
```

資料庫儲存物件陣列；讀取時若遇到舊資料（純字串）轉成 `{text, source_idx: null, source_sec: null}`。M04 的 `PATCH /summary` 與匯出、前端皆以此形狀為準。

#### K7 狀態機與保護

- 狀態維持 6 種：`queued`、`transcribing`、`summarizing`、`transcribed`、`done`、`failed`。**本期不新增狀態。**
- 處理中（`queued`、`transcribing`、`summarizing`）所有修改類端點回 409 `INVALID_STATE`。
- **重新生成**＝狀態 `summarizing` 且已存在摘要列。它失敗時一律回到 `done` 並寫 `error_message`（橫幅用），**不得**進入 `failed`、**不得**清除既有資料；伺服器重啟造成的中斷同理（見 M05）。
- 結果內容（摘要、待辦、決議）的編輯與新增，只在 `done` 時允許。

#### K8 前端槽位與 ResultContext

槽位項目格式：`{ id, order, priority?, component, when?(meeting) }`；`order` 決定排序；覆蓋型槽位以 `priority` 較高者勝出（同 id 同 priority 於開發模式報錯）。

| 槽位 | 基線內容（S0-B 註冊） | 預期使用者 |
|---|---|---|
| `nav.links` | 會議列表、新增會議 | M09、M10、M15 |
| `routes` | `/`、`/new`、`/meetings/:id` | M09 `/search`、M10 `/todos`、M12 `/meetings/:id/print`、M15 `/eval`、M17 `/login`、M18 `/s/:token` |
| `list.filters`、`list.rowBadges`、`list.empty` | 狀態篩選、狀態徽章、空狀態 | M16、M06 |
| `new.inputTabs`、`new.options` | 音檔／錄音／貼上逐字稿；標題、日期、參與者、保留音檔、產生摘要 | M07（模板下拉）、M06 |
| `result.banner` | 失敗、處理中、金鑰未設定 | M05、M01 |
| `result.topbar` | （空） | M03 播放器 |
| `result.headerActions` | 編輯、刪除 | M05、M18 |
| `result.exportMenu` | Markdown、.txt、.srt | M11、M12 |
| `result.summary.sections` | `overview`、`keyPoints`、`actions`、`decisions`（唯讀版，覆蓋型） | M02（新增 `openQuestions`）、M04（覆蓋為可編輯版） |
| `result.transcript.toolbar` | 複製、下載 | M08 |
| `result.transcript.row` | 基線句列（覆蓋型） | M08（編輯列） |
| `result.jumpHandlers` | 切到逐字稿分頁並標亮 | M03（有音檔時加上 seek 與播放） |
| `result.item.extraFields` | （空；由 M04 提供插入點） | M13b（日期選擇器） |

`ResultContext` 提供：`meeting`、`reload()`、`readOnly`（分享頁與未來唯讀情境，**所有可編輯元件必須遵守**）、`processing`、`currentSec`、`jumpTo({source_idx, source_sec})`、`seek(sec)`。深層連結：`/meetings/:id?seg=<idx>&tab=summary|transcript`（M09、M10 跳回來源句用）。

型別擴充：模組以 TypeScript 介面合併（`declare module "…/api/types" { interface Meeting { … } }`）加欄位，不修改共用型別檔。

#### K9 匯出模型

`services/export_model.py` 的 `ExportModel`（會議基本資料、逐字稿、摘要、重點、待確認事項、待辦、決議）是**所有匯出格式的唯一資料來源**。新欄位只改這個檔（由 M02 一次補上 `open_questions`）；各格式只負責呈現。

#### K10 錯誤碼

沿用既有格式 `{"error": {"code", "message"}}` 與既有代碼。模組新增的代碼寫在自己的模組卡，不得改動既有代碼語意。

---

## 4. 模組總覽與關係

### 4.1 模組清單

| ID | 名稱 | 等級 | 負責 | 人天 | 硬依賴 | 軟依賴 |
|---|---|---|---|---|---|---|
| S0-A | 後端接縫與共用欄位 | 必做 | hhyn07 | 3 | — | — |
| S0-B | 前端接縫與 Mock | 必做 | hhyn07 | 3 | — | — |
| M01 | 語意驗證（負責人、期限、去重） | 必做 | 另一位同學 | 1.5 | S0-A | M02 |
| M02 | 待確認事項與重點來源 | 必做 | 另一位同學 | 2 | S0-A、S0-B | — |
| M03 | 音檔串流與播放器・來源跳轉 | 必做 | 另一位同學 | 2.5 | S0-A、S0-B | — |
| M04 | 人工編輯（摘要、待辦、決議） | 必做 | 另一位同學 | 4 | S0-A、S0-B | — |
| M05 | 重新生成與合併 | 必做 | 另一位同學 | 4 | S0-A、S0-B | M01、M04 |
| M06 | 示範模式 | 必做 | 另一位同學 | 1.5 | S0-A、S0-B | M02、M03、M04 |
| T-1 | 真實 Gemini API 冒煙驗證 | 必做 | 待定（原 A） | 0.5 | — | — |
| T-2 | 文件與狀態同步 | 必做 | 待定（原 B） | 0.5 | — | — |
| M07 | 會議類型模板 | 選做 O1 | A | 1 | S0-A、S0-B | M05 |
| M08 | 逐字稿編輯與說話者改名 | 選做 O1 | B | 2.5 | S0-A、S0-B | M05 |
| M09 | 全文搜尋 | 選做 O1 | A | 3.5 | S0-A、S0-B | — |
| M10 | 跨會議待辦看板 | 選做 O1 | B | 3 | S0-A、S0-B | — |
| M11 | 匯出 Word | 選做 O2 | B | 2 | S0-A、S0-B | M02 |
| M12 | 匯出 PDF（列印版） | 選做 O2 | B | 1.5（伺服器端 3） | S0-A、S0-B | M02 |
| M13a | 待辦期限日期・後端（LLM 輸出 `due_date`） | 選做 O2 | A | 1 | S0-A | M01 |
| M13b | 待辦期限日期・前端（看板逾期、日期選擇器） | 選做 O2 | B | 1 | **M10、M04** | — |
| M14 | 品質評估（CLI＋報告） | 選做 O2 | A | 3 | S0-A | M01、M07 |
| M16 | 標籤與會議系列 | 選做 O2 | B | 3 | S0-A、S0-B | M09、M10 |
| M17 | 簡易登入與資料隔離 | 選做 O3 | B | 4 | S0-A、S0-B | — |
| M18 | 分享唯讀連結 | 選做 O3 | A | 3 | S0-A、S0-B | M03、M17 |
| M19 | 長會議分段處理 | 選做 O3 | A | 3.5 | S0-A | M01 |
| M20 | 自動說話者區分 | 選做 O3 | A | 3.5 | S0-A、S0-B | M08 |
| M21 | STT 轉接層（本機語音轉文字） | 選做 O3 | A | 2 | S0-A | — |
| M15 | 評估面板 | 選做 O3 | B | 2 | S0-B、**M14** | — |
| M22 | 前端自動化測試 | 選做 O3 | B | 2 | S0-B | — |
| M23 | 維運小工具（備份、磁碟空間） | 選做 O3 | A | 1 | S0-A | — |

### 4.2 關係圖

實線＝硬依賴，虛線＝軟依賴。**所有模組都依賴 S0（hhyn07 負責後端與前端），圖中不重複畫。** 橘色＝另一位同學（必做 M01～M06）；選做模組的藍色＝原規劃 A、綠色＝原規劃 B，待重新分配。

```mermaid
flowchart LR
  classDef A fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef B fill:#dcfce7,stroke:#16a34a,color:#0f172a
  classDef C fill:#ffedd5,stroke:#ea580c,color:#0f172a

  subgraph MUST["必做"]
    M01["M01 語意驗證"]:::C
    M02["M02 待確認事項"]:::C
    M05["M05 重新生成與合併"]:::C
    M03["M03 音檔播放與來源跳轉"]:::C
    M04["M04 人工編輯"]:::C
    M06["M06 示範模式"]:::C
  end

  subgraph O1["選做 O1"]
    M07["M07 會議模板"]:::A
    M09["M09 全文搜尋"]:::A
    M08["M08 逐字稿編輯"]:::B
    M10["M10 待辦看板"]:::B
  end

  subgraph O2["選做 O2"]
    M13a["M13a 期限·後端"]:::A
    M14["M14 品質評估"]:::A
    M11["M11 匯出 Word"]:::B
    M12["M12 匯出 PDF"]:::B
    M13b["M13b 期限·前端"]:::B
    M16["M16 標籤與系列"]:::B
  end

  subgraph O3["選做 O3"]
    M18["M18 分享連結"]:::A
    M19["M19 長會議分段"]:::A
    M20["M20 說話者區分"]:::A
    M21["M21 STT 轉接層"]:::A
    M23["M23 維運工具"]:::A
    M17["M17 登入"]:::B
    M15["M15 評估面板"]:::B
    M22["M22 前端測試"]:::B
  end

  M13b --> M10
  M13b --> M04
  M15 --> M14

  M01 -.-> M02
  M05 -.-> M01
  M05 -.-> M04
  M07 -.-> M05
  M08 -.-> M05
  M06 -.-> M02
  M06 -.-> M03
  M06 -.-> M04
  M11 -.-> M02
  M12 -.-> M02
  M13a -.-> M01
  M14 -.-> M01
  M14 -.-> M07
  M16 -.-> M09
  M16 -.-> M10
  M18 -.-> M03
  M18 -.-> M17
  M19 -.-> M01
  M20 -.-> M08
```

**讀圖重點：** 除 S0 外，全系統只有 **3 條硬依賴**（M13b→M10、M13b→M04、M15→M14），其餘都是「有了更好、沒有也能獨立驗收」。因此兩人除了 S0 之外幾乎沒有「等對方」的情境。

### 4.3 各模組的「提供」與「被誰使用」

| 模組 | 提供（別人可以依賴的東西） | 被使用於 |
|---|---|---|
| S0-A | K1 欄位、K2 擴充點、`deps`、`similarity.similar()`、`ExportModel`、命名遷移、`FAKE_LLM` | 全部後端 |
| S0-B | K8 槽位、`ResultContext`、`api/http.ts`、mock 層、`?seg=` 深層連結 | 全部前端 |
| M01 | 後處理序號 200／300；`unverified_ratio`（meeting_view） | M02、M05、M13a、M14、M19 |
| M02 | `open_questions` 的生成與顯示；`ExportModel` 含待確認事項 | M06（示範資料）、M11、M12 |
| M03 | `seek()` 與播放器；`GET /meetings/{id}/audio`（Range） | M06、M18 |
| M04 | 摘要／待辦／決議的 CRUD；`result.item.extraFields`；鎖定欄位的寫入 | M05（讀鎖定）、M06、M13b |
| M05 | `POST /meetings/{id}/regenerate`；`summary_stale`；`is_new` 標示；修正 retry／repair | M07（更換模板並重新產生）、M08（過時橫幅） |
| M06 | `POST /api/demo`、示範資料（含契約測試） | 全員的測試資料 |
| M07 | 模板登記與提示詞規則 | M05、M14 |
| M08 | `transcript_edited_at` 的寫入、逐字稿編輯 API | M05、M20 |
| M09 | `GET /api/search`、`/search` 頁 | M16（以標籤篩選） |
| M10 | `GET /api/action-items`、`/todos` 頁 | M13b、M16 |
| M13a | `due_date` 的生成（後處理序號 400） | M10、M13b |

---

## 5. 必做模組

> 每張模組卡的「可先行」＝不必等 S0 完成就能開始、且不會與別人衝突的部分。

### 5.1 S0-A 後端接縫與共用欄位

| 負責 | hhyn07 | 等級 | 必做 | 估算 | 3 人天 |
|---|---|---|---|---|---|

**範圍（依序）**

1. **拆路由（純搬移，0.5d）：** `routes/meetings.py` → `meetings_core`（建立、讀取）、`meetings_manage`（修改、刪除、刪音檔）、`pipeline_ctl`（retry、summarize）、`items`（待辦）、`export_routes`（匯出與下載）、`health`。`main.py` 改為自動掛載 `routes/` 下所有含 `router` 的檔案。
2. **拆資料層（純搬移，0.25d）：** `db.py` → `db/` 套件，`__init__.py` 重新匯出既有函式名稱。
3. **命名遷移（0.5d）：** 見 §3.2；legacy 1、2 保留；補上 `20261116_000_s0_shared_columns`（K1）。
4. **擴充點與外掛載入（1d）：** `hooks.py`（K2）、`plugins/` 自動匯入、`prompt.py`（提示詞組裝＋規則）、`postprocess.py`（後處理鏈，序號 100 為現有 `resolve_sources`）、`exporters/`（Markdown 搬進來）＋通用匯出端點、`export_model.py`（K9）、列表端點的 `register_meeting_filter` 支援。
5. **`deps.py`（0.25d）：** `require_meeting`、`scope`（K3）；既有路由全部改用。
6. **形狀變更（0.25d）：** `key_points` 物件形狀與舊資料轉接（K6）；`save_summary` 補寫 `generated_at`；`similarity.similar(a, b) -> float`（去標點與空白後以 difflib ratio 計算）。
7. **`FAKE_LLM` 開發開關（含 `samples/` 固定內容，0.25d）。**

**驗收**

1. 既有 62 個測試函式全數通過；`/openapi.json` 的路徑與方法集合與改動前相同（以快照測試比對）。
2. **「零修改擴充」測試：** 測試程式在暫存目錄動態寫入一個範例模組（一個 route、一個 plugin 註冊 hook、一個 migration），重新載入應用後三者都生效，且**沒有修改任何既有檔案**。
3. 從 v0.3 資料庫（`user_version = 2`）升級：資料保留；`schema_migrations` 建立；重複啟動不重跑；人為讓某個遷移失敗時整步回滾並中止啟動。
4. 舊資料的字串 `key_points` 經 API 回傳為 `{text, source_idx: null, source_sec: null}`。
5. `FAKE_LLM=true` 且無金鑰時，音檔輸入可走完到 `done`。
6. 契約測試（K3）：`routes/`、`plugins/` 中沒有直接呼叫 `db.get_meeting(`。

**可先行：** 無（它本身就是起點）。
**完成後：** hhyn07 自行審核並合併 S0-A 的 PR（不需另一位同學審核）。

### 5.2 S0-B 前端接縫與 Mock

| 負責 | hhyn07 | 等級 | 必做 | 估算 | 3 人天 |
|---|---|---|---|---|---|

**範圍（依序）**

1. **拆結果頁（1.5d）：** `MeetingResult.tsx` → `ResultPage`＋`ResultContext`＋`SummaryTab`（`overview`、`keyPoints`、`actions`、`decisions` 為獨立區塊元件，經 `result.summary.sections` 註冊）＋`TranscriptTab`（句列經 `result.transcript.row` 註冊）。行為與 v0.3 完全相同。`key_points` 改為物件形狀（K6）。支援 `?seg=`、`?tab=` 深層連結。
2. **槽位與自動載入（0.5d）：** `slots.ts`、`modules/*/index.ts` 以 `import.meta.glob` 自動載入；K8 所列槽位與 `nav.links`、`routes`；`api/http.ts` 與 `addInterceptor`；`api.ts` 拆為 `api/types.ts` 與各模組自己的 `api.ts`。
3. **Mock 層（0.75d）：** `VITE_MOCK=1` 時攔截 `/api/*`，由各模組的 `mock.ts` 提供處理器；共用 fixtures 含「已完成（含待辦、決議、來源）」「轉寫中」「失敗」三種會議，形狀完全符合 K1、K6。可不引入新依賴（自製 fetch 攔截約 60 行），或採用 MSW，二擇一。
4. **測試與 CI（0.25d）：** Vitest 就緒，至少一個槽位排序與覆蓋規則的測試；CI 跑後端 pytest、前端 lint、build、Vitest。

**驗收**

1. **「零修改擴充」測試：** 只新增 `modules/_example/`（一個槽位元件＋一條路由＋一個 mock），列表頁、結果頁即顯示該元件、可進入該路由，**沒有修改任何既有檔案**。
2. `VITE_MOCK=1`、不啟動後端時，可瀏覽列表、三種狀態的結果頁、新增頁。
3. 拆分後的結果頁以 v0.3 現有流程逐項比對無差異：貼上逐字稿建立會議、結果頁兩個分頁切換、來源標籤跳轉、待辦勾選、匯出 Markdown 與逐字稿、失敗重試、刪除。
4. CI 全綠。

**可先行：** 全部（只改 `frontend/`，不依賴 S0-A）。
**完成後：** hhyn07 自行審核並合併 S0-B 的 PR（不需另一位同學審核）。S0 全部完成後通知另一位同學開始 M01～M06。

### 5.3 M01 語意驗證

| 負責 | 另一位同學 | 等級 | 必做 | 估算 | 1.5 人天 |
|---|---|---|---|---|---|
| 硬依賴 | S0-A | 軟依賴 | M02（待確認事項也套用來源檢查） | | |
| 新增檔案 | `services/validators.py`、`plugins/validation.py`、`tests/test_validators.py`；前端 `modules/validation/Banner.tsx` | | | | |

**規則（摘要後處理，序號 200／300）**

| 規則 | 處理 |
|---|---|
| 負責人不在參與者名單，**也**未出現在逐字稿（說話者或文字） | 改為「未指定」。參與者名單為空時，只檢查逐字稿 |
| 期限字樣在逐字稿找不到對應的日期或期限詞 | 清為 `null`（寧缺勿濫）。判定：從 `due` 抽出期限關鍵詞（數字日期、星期、明天／後天、本週／下週、月底等），**任一**關鍵詞在逐字稿（正規化全形半形、中文數字與阿拉伯數字後）找不到即清除 |
| 重複項：來源相同或相差 ≤ 2（任一方為空則略過此條件），且 `similar()` ≥ `DEDUP_SIM_THRESHOLD`（初始 0.8，**未經驗證，待 M14 或樣本校正**） | 合併為一項，保留來源較早者 |
| 待辦＋決議中來源未確認的比例 > 50% | 照常保存；`add_meeting_view` 加 `unverified_ratio`，結果頁以橫幅提示「多數項目的來源未能確認，請人工核對」 |

**驗收**（對應 v1.0 9.2.4 的第 2 點）

1. 以 mock LLM 回傳：不存在的 `source_idx`（基線已處理）→ 來源未確認；不在名單的負責人 → 「未指定」；逐字稿沒有的日期 → `null`；逐字稿有出現的「下週五」→ 保留。
2. 去重：來源相差 2 且相似度達門檻合併；相差 3 或相似度不足不合併；邊界各有測試。
3. 橫幅只在比例 > 50% 時出現。

**可先行：** 純函式與單元測試（不需 S0 完成）。

### 5.4 M02 待確認事項與重點來源

| 負責 | 另一位同學 | 等級 | 必做 | 估算 | 2 人天 |
|---|---|---|---|---|---|
| 硬依賴 | S0-A、S0-B | 軟依賴 | — | | |
| 新增檔案 | `services/llm_schema_v2.py`（或擴充 `schemas.py` 內 LLM 輸出模型）、`plugins/open_questions.py`、`tests/test_open_questions.py`；前端 `modules/open-questions/` | | | | |

**規則**

- **LLM 輸出 schema：** `key_points: [{text, source_idx}]`（1 到 7 項）、`open_questions: [{text, source_idx}]`（0 到 5 項，超過 5 項時保留前 5 項，**不視為格式錯誤**）、`action_items`、`decisions` 不變。
- **提示詞新增規則：** 無法由逐字稿判斷、需要與會者之後確認的事項放入 `open_questions`，不要硬歸類為待辦或決議；重點同樣填 `source_idx`。
- **來源回填：** 擴充 `resolve_sources` 涵蓋重點與待確認事項（序號 100 的後處理）。
- **儲存與讀取：** `summaries.open_questions`（K1）；重新生成合併由 M05 處理，本模組只負責首次生成。
- **前端：** `result.summary.sections` 新增 `openQuestions`（order 250；為空時不顯示）；重點的來源標籤已由 S0-B 的 `keyPoints` 區塊呈現，不需另改。
- **匯出：** 於 `export_model.py` 補上 `open_questions`，Markdown 匯出新增「待確認事項」區塊。
- **舊資料：** v0.3 以前的會議不重算；`open_questions` 為 `[]`，重點無來源。

**驗收**

1. 範例會議中，所有重點、待確認事項、待辦、決議的 `source_idx` 都指向存在的句子，`source_sec` 等於該句的 `start_sec`。
2. 只有 1 到 2 個重點的短會議成功完成。
3. mock LLM 回傳 8 項待確認事項，結果保留 5 項且狀態為 `done`。
4. 舊會議照常顯示（重點無來源標籤、無待確認區塊）。

**可先行：** schema、提示詞、單元測試（後端）。

### 5.5 M03 音檔串流與播放器・來源跳轉

| 負責 | 另一位同學 | 等級 | 必做 | 估算 | 2.5 人天 |
|---|---|---|---|---|---|
| 硬依賴 | S0-A、S0-B | 軟依賴 | — | | |
| 新增檔案 | `routes/audio.py`、`services/rangefile.py`、`tests/test_audio_route.py`；前端 `modules/audio/`（`AudioPlayer.tsx`、`index.ts`、`mock.ts`） | | | | |

**後端：** `GET /api/meetings/{id}/audio`

- 支援單一 `Range`（`206`、`Content-Range`、`Accept-Ranges: bytes`）；無效範圍 `416`；音檔已刪除或逐字稿輸入的會議回 404 `NOT_FOUND`。
- 依 `deps.require_meeting`（K3）。`Content-Type` 依副檔名。
- 實作可使用框架內建的檔案回應或自行串流，**以測試證明 206 行為**；前端 nginx 代理需確認不吞掉 `Range` 標頭（目前 `nginx.conf` 的 `/api/` 區塊為單純 `proxy_pass`，預期可通過，驗收時實測）。
- `services/rangefile.py` 提供可重用的 Range 串流函式（M18 分享音檔時可共用）。

**前端：**

- `AudioPlayer` 註冊於 `result.topbar`：音檔存在（`audio_available`）時固定在頁面頂端；顯示目前位置；手機寬度縮為精簡列；鍵盤可操作、有 `aria-label`。
- 更新 `ResultContext.currentSec`（≤ 4 次／秒）與 `seek(sec)`。
- `result.jumpHandlers` 加入處理器：來源標籤或句子被點擊時，若有音檔且 `has_timestamps`，從該句 `start_sec` 起播放；否則只定位。
- 逐字稿播放時標亮對應句（最後一個 `start_sec ≤ currentSec` 的句子）；使用者手動捲動後 5 秒內不自動捲動。
- 點擊逐字稿任一句也可跳轉播放。

**驗收**（v1.0 9.2.5，第 2 點改寫，見 O-8）

1. 點任一待辦的來源標籤：逐字稿捲到該句並標亮。
2. 有音檔時，播放起點等於該句 `start_sec`（播放器精度內，±0.5 秒）。
3. 音檔已刪除或逐字稿輸入的會議：來源標籤仍定位到逐字稿，不播放，也不顯示播放器。
4. 瀏覽器開發者工具拖曳播放進度時，伺服器回 206。

**可先行：** 播放器元件（以測試音檔與 mock 開發）、Range 串流函式與測試。

### 5.6 M04 人工編輯（摘要、待辦、決議）

| 負責 | 另一位同學 | 等級 | 必做 | 估算 | 4 人天 |
|---|---|---|---|---|---|
| 硬依賴 | S0-A、S0-B | 軟依賴 | — | | |
| 新增檔案 | `routes/summary_edit.py`、`routes/items_edit.py`、`services/edit_rules.py`、`tests/test_edit.py`；前端 `modules/editing/`（`EditableText.tsx`、各區塊的可編輯版、`index.ts`、`mock.ts`） | | | | |

**API**（全部 `done` 才可用，否則 409；處理中 409；找不到 404；欄位驗證失敗 422）

| 端點 | 說明 |
|---|---|
| `PATCH /api/meetings/{id}/summary` | body：`{overview?, key_points?: [{text, source_idx?}]}`；成功後 `summaries.edited_by_user = 1`。`key_points` 整份取代，1 到 7 項 |
| `POST /api/meetings/{id}/action-items` | body：`{task, owner?, due?, due_date?}`；`origin = 'manual'`（鎖定），`source_idx = null` |
| `PATCH /api/meetings/{id}/action-items/{item_id}` | 擴充既有端點（原本只有 `is_done`）：可改 `task`、`owner`、`due`、`due_date`、`is_done`、`is_new`。**改內容欄位 → `edited_by_user = 1`；只改 `is_done` 或 `is_new` → 不鎖定**。任何變更都會清 `is_new` |
| `DELETE /api/meetings/{id}/action-items/{item_id}` | 刪除（含鎖定項） |
| `POST`、`PATCH`、`DELETE /api/meetings/{id}/decisions[/{item_id}]` | 決議，規則相同（`content` 取代 `task`，沒有 `is_done`） |

驗證：`task`、`content` 1 到 500 字；`owner` ≤ 50 字（空白改為「未指定」）；`due` ≤ 50 字；`due_date` 為 `YYYY-MM-DD` 或 `null`；`overview` 1 到 2000 字。

**前端（覆蓋型槽位，priority 高於基線）：** 概要、重點、待辦、決議皆可就地編輯、新增、刪除（刪除前確認）；鎖定項顯示鎖頭與提示「人工修改，重新產生時會保留」；`is_new` 顯示「新」；手動項顯示「手動新增」（K5）；`ResultContext.readOnly` 或 `processing` 時停用並顯示原因；提供 `result.item.extraFields` 插入點；修改採樂觀更新、失敗還原並顯示 `role="alert"` 錯誤；全程鍵盤可操作。文字一律以純文字渲染（不使用 `dangerouslySetInnerHTML`）。

**驗收**（v1.0 9.2.6 第 3 點＋CRUD）

1. 改內容 → 鎖定；只勾選完成 → 不鎖定；手動新增 → `origin = manual`。
2. 處理中或非 `done` 時所有寫入端點回 409；別場會議的 `item_id` 回 404。
3. 摘要改過後 `summaries.edited_by_user = 1`。
4. 重新整理後所有編輯仍在；`is_new` 在編輯、勾選、確認後消失。

**可先行：** `EditableText` 等純展示元件、驗證規則函式與測試。

### 5.7 M05 重新生成與合併

| 負責 | 另一位同學 | 等級 | 必做 | 估算 | 4 人天 |
|---|---|---|---|---|---|
| 硬依賴 | S0-A、S0-B | 軟依賴 | M01（後處理）、M04（產生鎖定項；沒有它時以 fixtures 驗證） | | |
| 新增檔案 | `services/merge.py`（純函式）、`routes/regenerate.py`、`plugins/regenerate.py`、`tests/test_merge.py`、`tests/test_regenerate.py`、`tests/test_contract_locks.py`；前端 `modules/regenerate/` | | | | |

**API：** `POST /api/meetings/{id}/regenerate`，body `{rewrite_summary?: boolean = false}`，回 202。

- `done`：進入重新生成。
- `failed` 且**沒有**摘要列：等同 retry（走一般管線）。
- `failed` 且有摘要列、處理中、其他狀態：409 `INVALID_STATE`。重複點擊第二次回 409。

**流程**

1. 狀態轉 `summarizing`（K7：此時 `GET` 仍回傳既有結果，修正 O-4；前端以唯讀顯示並標示「重新產生中」）。
2. 以目前逐字稿（含人工修改的文字與說話者）、模板指示（K2 `add_prompt_rule`）呼叫摘要策略，套用後處理鏈。
3. **合併（同一交易）**，對待辦與決議各自執行 `merge.plan_merge(old, new)`：
   - 鎖定項（K4）原樣保留。
   - 新項目與某鎖定項「來源相近（`source_idx` 相差 ≤ 2，任一方為空則略過此條件）且 `similar()` ≥ `MERGE_SIM_THRESHOLD`」→ 視為重複，捨棄新項目。`MERGE_SIM_THRESHOLD` 初始 0.6（**未經驗證，待校正**）。
   - 新項目與未鎖定的舊 AI 項目符合同樣判定 → 沿用舊項目的 `id` 與 `is_done`，內容以新結果更新。
   - 其餘新項目新增，`is_new = 1`。
   - 沒有對應新項目的未鎖定舊 AI 項目刪除，但 `is_done = 1` 者一律保留。
   - 比對為一對一貪婪配對，結果必須是確定性的（同輸入同輸出）。
4. 摘要：`summaries.edited_by_user = 0` → 概要、重點、待確認事項整批以新結果取代；`= 1` → 預設保留人工版本，`rewrite_summary = true` 才覆蓋。
5. 成功：更新 `summaries.generated_at`、清除 `error_message`、狀態回 `done`。
6. **失敗：** 資料完全不變、狀態回 `done`、`error_message` 寫入原因（這是「`done` 時 `error_message` 為空」的唯一例外）；下次成功時清除。

**必須一併修正的既有行為（R-1，資料遺失風險）**

- `db.repair_interrupted()`：啟動時若 `status = summarizing` 且已有摘要列 → 改回 `done`，`error_message = "重新產生被中斷，原內容未變動"`，**不得**設為 `failed`。
- `pipeline.prepare_retry()`：已有摘要列時**不得** `clear_summary()`。
- 以上兩點各有測試。

**過時判斷：** `add_meeting_view` 加 `summary_stale = transcript_edited_at > generated_at`（任一為空視為 `false`）與 `generated_at`。

**前端（只用槽位）：** `result.banner`：過時橫幅「逐字稿已修改，摘要可能過時」＋「重新產生」按鈕、失敗橫幅「重新產生失敗，原內容未變動：{原因}」；`result.headerActions`：「重新產生」按鈕（處理中停用並說明原因）→ 說明視窗：列出「人工修改、手動新增、已完成的待辦會保留」，附「一併重寫摘要與重點」核取方塊（預設不勾；摘要未被人工改過時不顯示）。

**驗收**（v1.0 9.2.6 第 1、2、4、5 點＋新增）

1. 手改一條待辦、新增一條待辦、勾選一條完成後重新生成：三條都在，內容與勾選不變。
2. 與鎖定項重複的新待辦不出現第二份。
3. 新增項目帶 `is_new = 1`。
4. 以 mock 讓 LLM 失敗：所有資料完全不變、狀態 `done`、有失敗橫幅。
5. 重新生成中途重啟服務：人工內容仍在、狀態回 `done`、按「重新產生」可再試（R-1 測試）。
6. 重新生成期間 `GET` 仍回傳既有結果。
7. 單元測試涵蓋合併各規則與門檻邊界（剛好等於門檻、相差 2 與 3 句、來源為空）。
8. **契約測試 `test_contract_locks`**：以 fixtures 直接寫入鎖定資料（不經 M04 端點），驗證 K4 語意；M04 端的行為變更不得讓它變紅。

**可先行：** `merge.py` 與其測試（純函式，只需 `similarity.similar`，可先在本模組內暫放，S0-A 完成後改用共用版）。

### 5.8 M06 示範模式

| 負責 | 另一位同學 | 等級 | 必做 | 估算 | 1.5 人天 |
|---|---|---|---|---|---|
| 硬依賴 | S0-A、S0-B | 軟依賴 | M02、M03、M04（示範資料需涵蓋其欄位） | | |
| 新增檔案 | `routes/demo.py`、`services/demo.py`、`demo/demo_meeting.json`（＋可選 `demo/demo.mp3`）、`tests/test_demo.py`；前端 `modules/demo/` | | | | |

**規則**

- `DEMO_MODE=true`（程式預設 false；`.env.example` 預設 true）時，列表空狀態（`list.empty`）與新增頁（`new.options`）出現「載入示範會議」。
- `POST /api/demo`：把內建範例複製成一場 `done` 會議（`is_demo = 1`，標題加「（示範）」），含逐字稿（≥ 40 句、有說話者）、概要、重點（含來源）、待確認事項、待辦（含一條來源未確認、一條有期限）、決議；可附 30–60 秒自編短音檔。**不呼叫 Gemini，不需金鑰。** 可重複載入，每次一場新的會議。
- **內容必須是團隊自編或自錄，不得使用他人的真實會議。**
- 載入器容錯：未知欄位忽略、缺少的選用欄位用預設值，使模組未完成時仍可載入。
- 列表以徽章（`list.rowBadges`）標示示範會議。

**驗收**（v1.0 9.2.11）

1. 在沒有金鑰、`FAKE_LLM` 關閉的環境下，一鍵載入後可完整操作：檢視、點來源、編輯、匯出、刪除。
2. **契約測試 `test_contract_demo_fixture`：** 示範資料可通過 `MeetingOut` 驗證與所有已註冊後處理器的檢查；任何模組新增欄位而示範資料沒跟上，這支測試會失敗。
3. 載入 3 次得到 3 場獨立會議；刪除其中一場不影響其他。

**收尾步驟（0.5d，最後做）：** 依當時已完成的模組補齊示範資料欄位。

### 5.9 T-1 真實 Gemini API 冒煙驗證

| 負責 | 待定（原 A） | 等級 | 必做 | 估算 | 0.5 人天（需要金鑰） |
|---|---|---|---|---|---|

- 執行 `backend/scripts/check_gemini.py`，並以一份 5 分鐘自錄音檔與一份 > 10 分鐘音檔各跑完整流程。
- 確認：模型名稱可用、轉寫逐段出現、時間戳記大致合理、摘要的 `source_idx` 有效比例；把結果、耗時、遇到的限速寫進 README。
- 以一份 60 分鐘逐字稿實測一次摘要品質，**決定 M19 是否需要做**。
- 若來源跳轉誤差過大，記錄並評估調小 `STT_CHUNK_MIN`。
- 建議在 S0 期間就先做（只需要金鑰，不依賴任何模組）。

### 5.10 T-2 文件與狀態同步

| 負責 | 待定（原 B） | 等級 | 必做 | 估算 | 0.5 人天 |
|---|---|---|---|---|---|

- 建立 `docs/STATUS.md`（模組狀態看板，§8.3）、`docs/contracts/`（把本文件 §3.4 搬進專案，作為單一事實來源）、`docs/changes/`、`docs/backlog.md`。
- 更新 README 的狀態表與目錄；隱私文字與本文件 §1 一致；`.env.example` 補新變數。
- 每個必做模組完成時，勾選本文件 §10.1 的對應項目。

---

## 6. 選做模組

> 認領方式：在 `docs/STATUS.md` 把負責人填上並標「進行中」。**必做完成前不認領 O2、O3**；O1 可在自己的必做做完後立刻認領。「建議負責」是起始建議，先做完必做者可跨手認領對方的選做，但**不接手對方的必做**。

### O1：優先選做

#### M07 會議類型模板（A，1 人天；軟依賴 M05）

- `plugins/templates.py` 以 `register_template` 登記三個模板，K1 的 `template` 欄位與基線驗證即生效：

| id | 名稱 | 重點指示（放入提示詞，不改 JSON schema） |
|---|---|---|
| `general` | 通用（預設） | 依現行提示詞 |
| `weekly` | 週會 | 重點依「本週進度、遇到的阻礙、下週計畫」整理；待辦偏重下週行動 |
| `project` | 專題討論 | 重點依「討論議題、提出的方案、取捨與結論、分工」整理；決議偏重方案選定 |
| `interview` | 訪談 | 重點依「受訪者的主要觀點與事實」整理；待辦通常很少，不要硬湊 |

- `GET /api/templates` → `[{id, name, description}]`；建立與 `PATCH /meetings/{id}` 的 `template` 由基線處理。
- 前端：`new.options` 下拉選單；結果頁標題旁顯示類型；更換模板時若 M05 存在，提供「更換並重新產生」。
- 匯出檔頭加註「會議類型：週會」。
- **驗收：** 單元測試確認各模板指示進入提示詞；未知 id → 422；同一份逐字稿用三個模板各跑一次，人工確認重點分組符合描述。

#### M08 逐字稿編輯與說話者改名（B，2.5 人天；軟依賴 M05）

- `PATCH /api/meetings/{id}/segments/{idx}`：`{text?, speaker?}`；`text` 1 到 2000 字、不可為空；`speaker` ≤ 20 字；不提供新增或刪除句子（保持 `idx` 穩定）。首次改文字時存 `original_text` 並 `edited = 1`；`POST …/segments/{idx}/restore` 還原。
- `POST /api/meetings/{id}/speakers/rename`：`{from, to}`（`to` 不可為空）；只影響 `speaker = from` 的句子；回傳影響句數；找不到 `from` → 404。
- 每次修改寫入 `meetings.transcript_edited_at`。僅 `transcript_complete` 且非處理中可改。
- 前端：`result.transcript.toolbar` 加「編輯模式」；`result.transcript.row` 以較高 priority 提供編輯列（「已編輯」標示、還原按鈕）；說話者批次改名視窗。
- **驗收：** 重新整理後仍在；批次改名只影響指定名字；修改後的說話者出現在匯出與下一次重新生成的輸入中；有 M05 時，修改後出現過時橫幅。

#### M09 全文搜尋（A，3.5 人天）

- 私有遷移建立 FTS5 虛擬表 `search_index`（trigram tokenizer，可搜中文子字串）與**資料庫觸發器**：`transcript_segments`、`summaries`（概要、重點、待確認事項，用 `json_each` 展開）、`action_items`、`decisions` 的新增、更新、刪除自動維護索引。**因此編輯、重新生成、刪除都不需要其他模組配合**，刪除會議靠外鍵級聯連帶清掉。
- 啟動時檢查 FTS5 與 trigram 可用，否則降級為 `LIKE`。1 到 2 字的查詢一律走 `LIKE`（上限 50 筆）。
- `GET /api/search`：`q`（必填）、`from`、`to`、`limit`、`offset`；帶 `scope`（K3）。回傳 `{items:[{meeting_id, title, meeting_date, kind, ref_id, snippet, highlights:[[start,end]]}], total}`；`snippet` 為純文字（前後約 20 字），命中位置以偏移量回傳，**不回傳 HTML**（避免 XSS）；依 bm25 排序。
- `python -m app.reindex`：重建索引。
- 前端：`/search` 頁（`routes`、`nav.links`）；結果按會議分組、命中詞標亮；點擊跳到 `/meetings/:id?seg=<idx>`。
- **驗收：** 只出現在某場逐字稿的詞能找到並定位該句；編輯逐字稿後新字可搜、舊字不再命中；刪除會議後搜不到；2 字詞（例「預算」）可搜；以 100 場自編會議量測並記錄查詢時間，目標 < 1 秒。

#### M10 跨會議待辦看板（B，3 人天）

- `GET /api/action-items`：`status`（`open`｜`done`｜`all`，預設 `open`）、`owner`、`meeting_id`、`limit`、`offset`；帶 `scope`；只含 `done` 會議的待辦；每項附會議標題與日期、`source_idx`。排序：`meeting_date` 新到舊（有 M13b 後改為 `due_date` 優先）。`PATCH /api/action-items/{id}` 只允許 `is_done`（內容修改回會議頁，由 M04 負責）。
- 前端：`/todos` 兩欄（未完成／已完成）、依負責人與會議篩選、直接勾選、點事項跳 `/meetings/:id?seg=`。
- **驗收：** 在兩場會議各勾一條，看板與會議內一致；依負責人篩選正確；僅 `done` 會議的待辦出現。

### O2：次要選做

#### M11 匯出 Word（B，2 人天；軟依賴 M02）

`register_exporter("docx", …)`；以 `python-docx` 由 `ExportModel` 產生；區塊與順序同 Markdown，待辦與決議為表格；`include_transcript`（預設 true）；設定中日韓字型（`eastAsia` 屬性）；僅 `done` 可匯出；檔名規則同 Markdown。`result.exportMenu` 新增項目。**驗收：** 可被 python-docx 重新開啟；60 分鐘逐字稿可匯出；表格不溢出頁面。（新增 Python 相依套件，須寫入 `requirements.txt`。）

#### M12 匯出 PDF（B，1.5 人天；伺服器端渲染 3 人天；軟依賴 M02）

- **預設做法（零相依）：** 前端 `/meetings/:id/print` 列印版頁面（專用 print CSS，`window.print()` 另存 PDF），`result.exportMenu` 顯示「列印／存成 PDF」。
- **進階做法（選）：** 伺服器端以 HTML 轉 PDF；Docker 映像必須內含 CJK 字型（例如 Noto Sans CJK TC），否則中文變方塊。
- **驗收：** PDF 中文無亂碼、可用文字擷取工具取回標題與待辦；60 分鐘逐字稿可輸出且表格不溢出。

#### M13a／M13b 待辦期限日期（A 1 人天＋B 1 人天）

- **契約：** `action_items.due_date`（K1，`YYYY-MM-DD` 或 `null`）。
- **M13a（A）：** LLM 輸出加 `due_date`，提示詞附會議日期，**只在能依會議日期明確推算時才填**；後處理序號 400：格式不合、早於會議日期者清為 `null`。與 M01 的 `due` 文字驗證互不干擾。
- **M13b（B，硬依賴 M10、M04）：** 看板逾期標紅（只看 `due_date`，沒有就不標逾期）、排序改為 `due_date`（空值排後）再依會議日期；`result.item.extraFields` 提供日期選擇器（寫入走 M04 的 PATCH）。
- **獨立開發：** B 用含 `due_date` 的 fixtures；A 用 mock LLM；兩邊互不等待。
- **驗收：** `due_date` 早於今天且未完成者標逾期；無 `due_date` 者不標；手動設定後重新整理仍在。

#### M14 品質評估（CLI＋報告）（A，3 人天；軟依賴 M01、M07）

- `eval/data/` 放 3 份自編會議（逐字稿＋人工標註：待辦的事項、負責人、期限、來源句；決議的內容、來源句）。**標註需由另一位成員交叉檢查（B，約 0.5 人天；這是本模組唯一需要共同工作的地方）。**
- `python -m eval.run`：以逐字稿輸入直接呼叫摘要階段（不含語音轉文字）；每份跑 3 次，記錄平均與範圍；輸出 `eval/results/<時間戳>.json` 與 `report.md`（含與上一次的差異、每份會議漏掉與多出的項目）。
- 比對：正規化後以 `similar()` 計算，≥ 0.5 視為同一項（一對一貪婪）；0.35 到 0.5 列為「待人工確認」，不計分。
- 指標：待辦召回率、待辦精確率、負責人正確率、期限正確率、決議命中率、來源有效率、來源準確率（與標註相差 ≤ 3 句）。
- **限制聲明：** 資料集自編且樣本少，只可比較修改前後，不可當作準確度承諾。**可用來校正 M01、M05 的相似度門檻。**
- **驗收：** 以 mock LLM 跑評估，指標與預期值一致（測試）；連續兩次執行可產出差異報告。

#### M16 標籤與會議系列（B，3 人天；軟依賴 M09、M10）

- 私有遷移建立 `tags`、`meeting_tags`、`series`（K1 已有 `meetings.series_id`）。標籤名稱同一範圍內唯一；一場會議最多屬於一個系列。
- API：`GET／POST／DELETE /api/tags`、`PUT /api/meetings/{id}/tags`、`POST /api/meetings/{id}/tags/suggest`（呼叫 LLM，最多 5 個、每個 ≤ 12 字，**只回傳建議，使用者確認後才儲存**）、`GET／POST／PATCH／DELETE /api/series`；以 `register_meeting_filter` 讓 `GET /api/meetings?tag=…&series=…` 生效。
- 前端：結果頁標籤列、列表頁篩選（`list.filters`）、`list.rowBadges` 顯示標籤。
- **驗收：** 建議標籤未確認前不入庫；篩選正確；刪除標籤不影響會議；刪除系列時會議保留並解除關聯。

### O3：有餘力才做

#### M17 簡易登入與資料隔離（B，4 人天）

- `AUTH_ENABLED=false`（預設）時行為與現在相同；開啟後所有端點需登入。
- 資料表 `users`、`sessions`（私有遷移）；密碼至少 8 字元，以 argon2id 或 bcrypt 雜湊（新增相依套件）；Email 轉小寫；session token 資料庫只存雜湊，以 httpOnly、SameSite=Lax cookie 傳遞，使用 https 時加 Secure，有效期 `SESSION_TTL_DAYS`；連續失敗 5 次鎖 10 分鐘（`RATE_LIMITED`）；`ALLOW_REGISTRATION=false` 時註冊回 403。
- 實作方式：`deps.scope()` 回傳 `owner_id`；`require_meeting` 比對擁有者，不符回 404（K3）。**不需要修改任何其他模組。**
- 啟用前建立的會議（`owner_id` 為空）由第一位註冊者接管。
- 端點：`/api/auth/register`、`login`、`logout`、`me`（`AUTH_ENABLED=false` 回 `{auth_enabled:false}`）。
- 前端：`/login`、`/register`（`routes`）；`addInterceptor` 處理 401 導向登入。
- **驗收：** 兩個帳號互相看不到、無法存取對方的會議（含直接用 id 存取音檔與匯出）；未登入 401；資料庫無明文密碼；登出後 session 立即失效。

#### M18 分享唯讀連結（A，3 人天；軟依賴 M03、M17）

- `share_links` 私有資料表；token 為 `secrets.token_urlsafe(32)`，**資料庫只存雜湊**；有效天數預設 `SHARE_DEFAULT_DAYS`、最長 90 天；是否包含音檔（預設否）。
- `POST /api/meetings/{id}/share`、`DELETE /api/share/{token}`、`GET /api/shared/{token}`（免登入、唯讀、不含擁有者資訊；過期或撤銷回 410 `LINK_EXPIRED`）；含音檔時 `GET /api/shared/{token}/audio`（共用 M03 的 Range 函式；若 M03 未做，則此選項停用）。刪除會議時以 `add_meeting_deleted` 清除連結。
- 前端：`result.headerActions` 的「分享」視窗（天數、是否含音檔、連結、撤銷）；`/s/:token` 以 `readOnly = true` 重用結果頁。
- **驗收：** 未含音檔的連結取不到音檔；過期與撤銷立即失效；連結無法列舉；分享頁無任何編輯或刪除操作。

#### M19 長會議分段處理（A，3.5 人天；軟依賴 M01）

- **先做 T-1 的 60 分鐘實測**；一次處理品質足夠就不做，在 README 註明。
- 以 `register_summarize_strategy("chunked", …)`：逐字稿字數超過 `LONG_TRANSCRIPT_CHARS`（初始 12,000）時，依段落邊界切成每段約一半門檻字數、相鄰重疊 5 句；逐段抽取（`source_idx` 為全域編號）；合併去重；再由 LLM 以各段重點產生整場概要與最後 3 到 7 個重點；任一段失敗視為摘要階段失敗，重試只重跑摘要。
- **驗收：** 約 20,000 字自編長逐字稿：`source_idx` 為全域且有效；概要涵蓋前中後段主要議題；單元測試涵蓋切段邊界（含重疊）與合併去重。

#### M20 自動說話者區分（A，3.5 人天，含 0.5 可行性實測；軟依賴 M08）

- 目前 STT 為 Gemini，所以做法需重新評估，**先花 0.5 人天實測**後二擇一：
  - **做法一（輕量）：** 在 STT 提示詞要求標註說話者並維持標籤一致。風險：各段獨立呼叫，跨段標籤可能不一致（需實測；未驗證）。
  - **做法二（沿用 v1.0）：** pyannote.audio 對音檔做說話者區分，依最大重疊指派；需要 `HF_TOKEN` 與模型授權，CPU 很慢。
- 不論做法：預設關閉（`DIARIZATION_ENABLED=false`）；以獨立背景工作在會議 `done` 後執行；狀態記在私有欄位 `diarization_status`；**不阻擋、不延遲摘要**；失敗只影響此狀態；重跑會覆蓋全部說話者標記，須使用者確認；手動標記（M08）永遠可用。
- **驗收：** 兩人對話自錄樣本跑完至少出現兩個標籤且大致正確（人工抽查）；故意讓它失敗時，其他功能不受影響。

#### M21 STT 轉接層（本機語音轉文字）（A，2 人天）

- 背景：v1.0 的 P3-5 假設預設為本機、雲端為備援；現況相反。本模組定義 `Provider` 介面（`transcribe_chunk(path, offset, duration, hint) -> list[segment]`），`STT_PROVIDER=gemini｜local`；本機實作為 faster-whisper，列為**選用**安裝（獨立的 `requirements-local.txt`，Docker 以建置參數控制），不影響預設映像大小。
- `/api/health` 的 `stt_provider` 已存在；隱私提示依其值切換文字（本機轉寫時說明「音檔不外送，摘要文字仍會送出」）。
- **驗收：** 以 fake provider 跑完整管線；切換 provider 不需改管線程式碼；`local` 缺少套件時給明確錯誤而非崩潰。

#### M15 評估面板（B，2 人天；硬依賴 M14）

`GET /api/eval/results`（讀 `eval/results/` 檔案）＋`/eval` 頁：最近一次與歷史趨勢、每份會議的漏掉與多出項目。**驗收：** 至少顯示兩次執行的比較。

#### M22 前端自動化測試（B，2 人天）

以 `VITE_MOCK=1` 為基礎：Vitest 元件測試（來源標籤跳轉、可編輯元件、槽位覆蓋、`readOnly` 停用）；Playwright 冒煙測試（載入示範會議、點來源、編輯、匯出）；接入 CI。**驗收：** CI 在無後端、無金鑰下全綠。

#### M23 維運小工具（A，1 人天）

`scripts/backup.sh`（SQLite 用 `.backup`＋音檔目錄）與還原說明；上傳前檢查磁碟剩餘空間，不足回 507 `INSUFFICIENT_STORAGE`。**驗收：** 備份還原後資料完整；空間不足時被拒絕且不留殘檔。

---

## 7. 延後項目（本期不做）

以下維持 v1.0 的「候選」狀態。S0 已預留所需的擴充點，日後可用同樣的「新增檔案」方式加入。

| 項目 | 日後可使用的接縫 |
|---|---|
| P3-1 跨會議問答（RAG） | M09 的索引（或另建向量表）、`scope` |
| P3-2 待辦帶入下一次會議 | M16 的系列、M10 的查詢 |
| P3-3 待辦提醒（Email；LINE 以官方最新公告為準） | M13a 的 `due_date` |
| P3-4 行事曆整合（OAuth、最小權限） | M13a 的 `due_date` |
| P3-6 即時轉寫（WebSocket） | M21 的 `Provider` 介面 |
| P3-7 話題時間軸 | 摘要後處理鏈、`result.summary.sections` |
| P3-8 多語言與摘要翻譯、自訂詞彙 | `add_prompt_rule` |
| P3-9 會議品質分析（發言比例） | M20 的說話者資料 |

---

## 8. 雙人分工與協作

### 8.1 兩人的模組清單

**目前分工（2026-11-20 起）：**

| | **hhyn07** | **另一位同學** |
|---|---|---|
| 必做 | S0-A（3）、S0-B（3）＝**6** | M01（1.5）、M02（2）、M03（2.5）、M04（4）、M05（4）、M06（1.5）＝**15.5** |
| 待定 | T-1（0.5，原 A）、T-2（0.5，原 B）、全部選做模組 | |

M01、M02、M05 的 PR 1（可先行的純函式部分）是 hhyn07 在分工變更前完成的，由另一位同學接手。

- **順序：** 先做完 S0 全部（S0-A、S0-B），另一位同學才開始 M01～M06（不並行）。
- **審核：** S0 的 PR 由 hhyn07 自行審核合併，不需另一位同學審核（§8.3 的「共用檔對方必審」在 S0 期間不適用）。

**原規劃（已不適用；選做模組的歸屬待重新分配前可參考）：**

| | **成員 A** | **成員 B** |
|---|---|---|
| 必做 | S0-A（3）、M01（1.5）、M02（2）、M05（4）、T-1（0.5）＝**11** | S0-B（3）、M03（2.5）、M04（4）、M06（1.5）、T-2（0.5）＝**11.5** |
| 選做 O1 | M07（1）、M09（3.5）＝4.5 | M08（2.5）、M10（3）＝5.5 |
| 選做 O2 | M13a（1）、M14（3）＝4 | M11（2）、M12（1.5）、M13b（1）、M16（3）＝7.5 |
| 選做 O3 | M18（3）、M19（3.5）、M20（3.5）、M21（2）、M23（1）＝13 | M17（4）、M15（2）、M22（2）＝8 |
| 合計（全部） | 32.5 | 32.5 |

**為什麼這樣分：** A 的模組集中在「AI 輸出與資料正確性」（驗證、合併、評估、索引），B 的模組集中在「使用者看得到與碰得到的功能」（播放、編輯、看板、匯出）。兩邊的相依只透過 K1–K10。

### 8.2 並行時間線

> 本節依原規劃的 A／B 分工估算，2026-11-20 分工變更後僅供參考。

| 階段 | A | B | 互等？ | 共同工時 |
|---|---|---|---|---|
| **P0 接縫** | S0-A（3d）；T-1 穿插 | S0-B（3d） | **無**（B 的 S0-B 只用 mock，不需等 S0-A） | 互審 S0 的 PR：各 0.25d |
| **P1 基礎功能** | M01 → M02（3.5d） | M03（2.5d）→ M06 的後端與骨架 | 無（兩邊都已有 S0） | 整合冒煙 0.5d（各自在自己機器跑對方的功能） |
| **P2 編輯與合併** | M05（4d） | M04（4d） | **無**（M05 以 fixtures 驗證鎖定語意，不需 M04 端點） | 整合冒煙 0.5d：實際「編輯→重新生成→驗證保留」走一遍 |
| **P3 收尾** | 空檔轉入選做 O1 | M06 收尾（0.5d）、T-2（0.5d） | 無 | 演練彩排（§10.3）：交叉執行，各 0.5d |

- 必做合計：A 11、B 11.5；**必須共同工作的時間約 2.5 人天，占總量約 11%**（互審 0.5、冒煙 1.0、彩排 1.0）。
- 日曆時間＝人天 ÷ 每週可投入天數。例：每人每週可投入 3 天，必做約 3.8 週；若每週 5 天，約 2.3 週。
- 兩人的必做工作量相近（11 與 11.5 人天），且除 S0 之外沒有硬性等待，因此不會有人長期空等。最長的單一依賴鏈只有 S0（3d）→ M05（4d）。

**S0 的順序提醒：** B 在 S0-B 完成前不要動後端 `routes/`、`db/`（還在被 A 搬移）；A 在 S0-B 完成前不要動 `frontend/`。這兩個期間因為目錄不重疊，不會衝突。

### 8.3 協作規則（遠端、非即時）

**路徑所有權：** 檔名帶模組名稱的檔案屬於該模組的負責人（`routes/<模組>.py`、`services/<模組>.py`、`plugins/<模組>.py`、`migrations/*_<模組>.py`、`tests/test_<模組>.py`、`frontend/src/modules/<模組>/`）。**只有以下「共用檔」需要對方審核：** `hooks.py`、`deps.py`、`main.py`、`migrations/*s0_shared*`、`frontend/src/slots.ts`、`api/http.ts`、`api/types.ts`、`result/ResultContext*`、`docs/contracts/`。

**契約變更流程：** 需要新增欄位、擴充點、槽位或改變 K1–K10 語意時：① 在 `docs/changes/<日期>-<主題>.md` 寫明需求、影響的模組、替代方案；② 對方回覆同意（24 小時內）；③ 由 S0 負責人（hhyn07，前後端皆是）以獨立 PR 合入；④ 才開始依賴它的實作。能用「模組私有欄位／表」解決的，不要動契約。

| 項目 | 做法 |
|---|---|
| 狀態看板 | `docs/STATUS.md`：每個模組一列（負責人、狀態：未開始／進行中／待 review／完成／阻塞、PR、一句備註）。每次收工更新 1–2 句 |
| 阻塞 | 在 STATUS 標「阻塞」，寫清楚問題與期待的回覆；對方 24 小時內回覆 |
| 決策紀錄 | `docs/decisions/<日期>-<主題>.md`，不留在聊天軟體 |
| 分支 | `a/m05-regenerate`、`b/m04-editing`（人＋模組＋簡述） |
| PR | 一個 PR 只做一個模組的一件事，建議 ≤ 400 行（不含測試資料）；描述含模組編號、驗證方式、是否動到共用檔、前端截圖 |
| Review | （例外：S0 的 PR 由 hhyn07 自行審核合併，見 §8.1）動到共用檔：對方必審；只動自己模組的新檔案：**可自行合併**，PR 描述註明「僅新增本模組檔案」，並在 24 小時內請對方事後瀏覽；對方 48 小時無回應且未動共用檔，可自行合併 |
| 主線 | `main` 隨時可 `docker compose up`；未完成的功能不註冊入口（槽位／路由不掛）即可隱藏 |
| 同步 | 開工前 `git pull --rebase main` |
| 新想法 | 只進 `docs/backlog.md`，不直接加入必做 |

**完成定義（每個模組）：** ① 驗收條件全部通過；② 後端有 pytest、前端有 Vitest 或手動驗收紀錄（截圖或錄影）；③ 日誌與 `error_message` 不含逐字稿或摘要內容（H-7）；④ 契約測試全綠；⑤ STATUS 標完成；⑥ 對方在自己環境以示範會議或 `FAKE_LLM` 操作過一次。

### 8.4 選做認領建議

| 情境 | 建議組合 | A（人天） | B（人天） |
|---|---|---|---|
| 時間偏緊 | O1 | 4.5 | 5.5 |
| 一般 | O1＋O2 | 8.5 | 13 |
| 完整 | O1＋O2＋O3 | 21.5 | 21 |

---

## 9. 非功能需求（沿用 v1.0 要點，標出對應模組）

| 類別 | 要求 | 負責模組 |
|---|---|---|
| 隱私 | 音檔與逐字稿會送 Gemini；介面固定提示；敏感會議不用免費方案；提供 `keep_audio` 與刪除音檔 | 基線、M21 |
| 資料完整 | 刪除會議級聯刪除全部衍生資料與音檔；遷移失敗整步回滾；備份與還原 | 基線、S0-A、M23 |
| 日誌衛生 | 日誌與 `error_message` 不含逐字稿或摘要內容；擴充點錯誤只記欄位與原因 | H-7、S0-A |
| 安全 | 上傳檢查（副檔名、大小、可解碼）；前端不使用 `dangerouslySetInnerHTML`；搜尋片段不回 HTML；分享 token 只存雜湊；登入 cookie 為 httpOnly、SameSite=Lax | M04、M09、M17、M18 |
| 效能 | 結果頁輪詢 2 秒；搜尋 100 場 < 1 秒；60 分鐘會議的匯出可完成；重新生成合併在單一交易 | M09、M11、M12、M05 |
| 可靠性 | 單一 worker；背景任務被重啟中斷後可恢復且不丟人工資料 | M05 |
| 可及性 | 狀態變化以 `aria-live` 通知；互動元素可用鍵盤；對比符合 WCAG AA；錯誤以 `role="alert"`；不只靠顏色傳達狀態 | 所有前端模組 |
| 響應式 | 手機寬度：列表單欄、播放器精簡列、表格可水平捲動 | M03、S0-B |

---

## 10. 測試與驗收

### 10.1 必做驗收清單（最低交付線）

- [ ] **S0-A**：測試全過、OpenAPI 快照不變、零修改擴充測試、升級與回滾、`FAKE_LLM` 走完
- [ ] **S0-B**：零修改擴充測試、Mock 模式可瀏覽、拆分後行為不變、CI 全綠
- [ ] **M01**：負責人／期限／去重三規則與邊界、橫幅
- [ ] **M02**：來源全部有效、短會議成功、待確認事項截斷、舊會議照常顯示
- [ ] **M03**：Range 206、來源跳轉定位並播放、無音檔時仍可定位
- [ ] **M04**：鎖定規則、處理中 409、編輯後重新整理仍在
- [ ] **M05**：人工內容在重新生成後保留、無重複、失敗不動資料、**重啟中斷不遺失人工內容**、期間仍顯示既有結果
- [ ] **M06**：無金鑰環境完整操作、示範資料契約測試通過
- [ ] **T-1**：真實 API 冒煙結果寫入 README
- [ ] **T-2**：STATUS、契約文件、README 同步
- [ ] **契約測試全綠**（見 10.2）

### 10.2 契約測試（任何模組都不得弄壞）

| 測試 | 防止什麼 |
|---|---|
| `test_contract_openapi_snapshot` | 既有端點被意外改動 |
| `test_contract_migrations` | 遷移無法從 v0.3 資料庫套用，或重複啟動重跑 |
| `test_contract_access`（K3） | 模組繞過 `require_meeting`，導致日後登入失效 |
| `test_contract_locks`（K4） | 鎖定語意被改壞，重新生成洗掉人工內容 |
| `test_contract_demo_fixture` | 新欄位沒有同步到示範資料 |
| `test_contract_hooks_isolated` | 某個擴充點拋例外就拖垮主流程 |
| 前端 slots 測試 | 槽位排序與覆蓋規則被改壞 |

### 10.3 現場演練腳本（必做版，彩排由「不是該功能開發者」的人執行）

1. 載入示範會議（無金鑰環境）→ 結果頁有摘要、重點、待確認事項、待辦、決議。
2. 點任一待辦的來源標籤 → 逐字稿定位並標亮；有音檔時開始播放。
3. 拖曳播放進度；點逐字稿任一句跳轉。
4. 修改一條待辦、新增一條待辦、勾選一條完成。
5. 按「重新產生」→ 說明視窗 → 確認；完成後三條都還在，出現「新」標示。
6. 貼上一份 .srt 逐字稿建立會議 → 摘要完成 → 匯出 Markdown。
7. 上傳一份 5 分鐘自錄音檔（需金鑰）：轉寫期間逐字稿逐段出現、摘要前即可下載 .txt。
8. 刪除會議 → 列表與音檔都消失。

---

## 11. 風險與已知問題

| # | 風險 | 對策 |
|---|---|---|
| R-1 | 重新生成被重啟中斷後按「重試」會清掉人工內容（見 O-3） | M05 修正 `repair_interrupted` 與 `prepare_retry`，並有測試 |
| R-2 | **S0 是起點，延誤會拖累所有人** | A、B 各做自己那一半且互不依賴，各限 3 人天；若超支，先砍 `FAKE_LLM` 與 Mock 的「自動化」程度，不砍槽位與擴充點本身 |
| R-3 | 純搬移重構可能弄壞既有行為 | 62 個既有測試＋OpenAPI 快照＋前端手動驗收腳本 |
| R-4 | 槽位與擴充點過度設計 | 只提供 K2、K8 列出的；新增需求走契約變更 |
| R-5 | 真實 Gemini API 從未被測過；模型名稱與行為會變動 | T-1；模型名稱為環境變數 |
| R-6 | Gemini 時間戳記為近似值，來源跳轉有數秒誤差（已知限制） | 驗收改為「播放起點＝句子 `start_sec`」；必要時調小 `STT_CHUNK_MIN` |
| R-7 | 去重與合併的相似度門檻（0.8、0.6）是初始值，未經驗證 | 以 M14 或自編樣本校正；門檻為環境變數 |
| R-8 | 長時間靜音或雜音時模型可能產生不存在的句子 | 提示詞已要求回傳空陣列，無法保證；人工編輯（M04、M08）是最後防線 |
| R-9 | 單一 worker 與 `BackgroundTasks`，量大會壞 | 範圍外；README 已註明 |
| R-10 | 新增 Python 相依套件（python-docx、argon2/bcrypt、可選 faster-whisper 或 pyannote） | 各自列在模組卡，寫入 `requirements*.txt`，選做不影響預設映像 |
| R-11 | 免費方案速率限制使多段轉寫遇到 429 | 已有退避重試與段落接續；T-1 記錄實測限速 |

---

## 12. 待決事項（已附預設，不需等待）

若未另行決定，**依預設進行**：

| # | 事項 | 預設 |
|---|---|---|
| 1 | 是否做登入 | 不做（M17 為 O3），`AUTH_ENABLED=false` |
| 2 | PDF 做法 | 列印版頁面（M12 預設做法） |
| 3 | 長會議分段 | 不做，除非 T-1 的 60 分鐘實測品質不足 |
| 4 | 示範模式預設 | 程式預設關、`.env.example` 預設開 |
| 5 | 相似度門檻 | 去重 0.8、合併 0.6，標為未驗證 |
| 6 | 說話者區分做法 | 先實測輕量做法（M20），不可行再評估 pyannote |
| 7 | Gemini 方案與資料保留 | 使用前各自查看官方最新條款；敏感內容不使用免費方案 |
| 8 | 部署目標 | 本機展示（localhost），不對外開放 |

---

## 附錄 A：與 v1.0、v0.3 文件的差異

| # | 差異 |
|---|---|
| 1 | 取代 v1.0 的版本路線圖（P0–P3）與分工章節，改以模組為單位；v1.0 的規則已併入各模組卡 |
| 2 | **新增 S0 接縫階段**與 K1–K10 契約，這是「減少共同開發時間」的核心機制 |
| 3 | P1-6 拆成 M04（編輯）與 M05（重新生成與合併）；P1-9 拆成 M11、M12；P2-2 拆成 M10、M13a、M13b；P2-3 拆成 M14、M15 |
| 4 | P1-11 示範模式升為必做（M06）；P1-7、P1-8 降為選做 O1；P1-10 降為選做 O3；P1-12 降為選做 O3 並以 T-1 實測決定 |
| 5 | P3-5 改寫為 M21（預設已是雲端，補本機選項）；P2-6 因 STT 改為 Gemini 而需重新評估做法 |
| 6 | 新增 R-1（重啟中斷後重試會清掉人工內容）與 O-4（重新生成期間結果消失）的修正要求 |
| 7 | 搜尋索引改由資料庫觸發器維護，使 M04、M05、M08 無須配合 |
| 8 | 驗收中「來源跳轉誤差 1 秒」改為「播放起點＝句子 `start_sec`」 |
| 9 | 隱私敘述改為以 Gemini 為準（沿用 v0.3 的修訂） |

## 附錄 B：PR 檢查清單

- [ ] 只新增本模組檔案（或已標示動到共用檔並請對方審核）
- [ ] 沒有直接呼叫 `db.get_meeting(`；沒有自行寫 SQL 讀寫來源欄位
- [ ] 可編輯元件遵守 `readOnly` 與 `processing`
- [ ] 新增的遷移只動自己的表或欄位
- [ ] 日誌與錯誤訊息不含逐字稿或摘要內容
- [ ] 新增或修改的欄位已同步到示範資料（M06 的契約測試會檢查）
- [ ] 後端 pytest／前端 Vitest 全綠；契約測試全綠
- [ ] `docs/STATUS.md` 已更新；驗收條件已逐項勾選
