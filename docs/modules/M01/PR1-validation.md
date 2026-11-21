# M01 PR 1：語意驗證（負責人、期限、去重、來源未確認比例）

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-21 |
| 性質 | 純新增檔案（外掛＋服務＋前端模組）；唯一改到既有檔案的地方是 `tests/test_hooks.py` 的兩個序號（見 1.5）與 `.env.example`（新增一個選用變數） |
| 動到共用檔 | 否（`hooks.py`、`main.py`、`slots.ts`、`api/types.ts` 都沒改；型別以介面合併擴充） |

## 1. 做了什麼

### 1.1 新增檔案

| 檔案 | 內容 |
|---|---|
| `backend/app/services/validators.py` | 全部規則的純函式：正規化、`verify_owner`、`verify_due`、`dedupe`、`unverified_ratio`，以及三個擴充點函式 |
| `backend/app/plugins/validation.py` | 只登記：`add_postprocessor(…, 200)`、`add_postprocessor(…, 300)`、`add_meeting_view(…)` |
| `backend/tests/test_validators.py` | 單元測試 86 個案例（含參數化）：規則、邊界、決定性、環境變數 |
| `backend/tests/test_validation_plugin.py` | 端到端 5 項：外掛有載入、管線套用三規則、`unverified_ratio`、非 done 不出現、驗證器崩潰不拖垮主流程 |
| `frontend/src/modules/validation/index.ts`、`Banner.tsx`、`Banner.test.tsx` | `result.banner`（order 150）橫幅；Vitest 測試 4 項 |
| `docs/modules/M01/` | 本文件、README、issues |

### 1.2 規則（對應規格書 §5.3 的表格）

| 序號 | 規則 | 實作重點 |
|---|---|---|
| 200 | **負責人**不在參與者名單，也未出現在逐字稿（說話者或文字）→ 「未指定」；名單為空只檢查逐字稿 | 全形半形、大小寫正規化；英文名字要整詞比對（`a` 不會命中 `meeting`）；單一個中文字不做子字串比對；`小明` 對名單 `王小明` 視為在名單（至少 2 字）；多位負責人（`小明、小強`）只保留有依據的名字 |
| 200 | **期限**：抽出關鍵詞，任一個在逐字稿找不到 → `null` | 兩邊用同一組正規化：週／周／禮拜／星期、這／本、號／日、`11/25`＝`2026-11-25`＝`11月25日`＝`十一月二十五號`、中文數字轉阿拉伯數字、`三天內`＝`3天內`。關鍵詞：日期、月、日、`N天／週／個月 內／後`、本／下／下下週、本／下月、週一～週日、週末、月底、月初、明天、後天、下次會議、會前、會後等。每條 regex 獨立比對，所以 `下週五` ＝ `下週` ＋ `週五` 兩個關鍵詞都要找到 |
| 200 | 期限抽不到任何關鍵詞（`盡快`、`Q4 結束前`） | **整句**（去掉結尾的「前」）要原樣出現在逐字稿，否則 `null`。`無／未定／N/A` 之類直接 `null` |
| 300 | **去重**：來源相同或相差 ≤ 2（任一方為空則略過此條件）且 `similar()` ≥ `DEDUP_SIM_THRESHOLD`（0.8）→ 合併，保留來源較早者 | 待辦用 `task`、決議用 `content` 比對；貪婪、依輸入順序，結果確定；留下者的負責人是「未指定」或期限為空時，用被丟棄者的補上；只有一方有來源則留有來源的 |
| view | `unverified_ratio` | 待辦＋決議中 `source_idx` 與 `source_sec` 都是 null 的比例；`origin = 'manual'` 的項目不列入分子分母（K5）；沒有項目 → null；只有 `done` 的會議才有此欄位 |
| 前端 | 橫幅 | `status = done` 且 `unverified_ratio > 0.5`（剛好 50% 不顯示）才出現「多數項目的來源未能確認，請人工核對」；純文字、有文字與圖示，不只靠顏色 |

### 1.3 設定

| 變數 | 預設 | 說明 |
|---|---|---|
| `DEDUP_SIM_THRESHOLD` | `0.8` | 去重相似度門檻（R-7：未經驗證，待 M14 或自編樣本校正）。空白、非數字、超出 0～1 都退回預設。呼叫時才讀取，不需要重啟就能在測試中覆寫。已寫入 `.env.example`（註解狀態，選用） |

沒有修改 `config.py`：這個變數只有本模組使用，放在 `validators.py` 內，避免和其他模組在共用的設定檔上衝突。

### 1.4 與規格書不同或規格書沒寫清楚的決定

| # | 決定 | 理由 |
|---|---|---|
| D-1 | 兩項待辦**都有明確且不同的負責人**時，即使文字很像也不合併 | 規格只寫來源與相似度；但「小明補測試資料」與「小華補測試資料」是兩份工作，合併會丟掉一個人的待辦。列入 M01-003 讓 hhyn07／同學確認 |
| D-2 | 期限抽不到關鍵詞時，要求整句在逐字稿出現 | 規格只定義「抽得到關鍵詞」的情況；不處理的話 `盡快` 這類無法驗證的期限會全部通過，與「寧缺勿濫」不符 |
| D-3 | 多位負責人逐一驗證 | `小明、小強` 若整串比對會因為包含 `小明` 而全部放行 |
| D-4 | `unverified_ratio` 排除手動新增項目 | K5：手動項目沒有來源是正常的 |
| D-5 | 只對待辦與決議去重，不處理重點、待確認事項 | 規格 §5.3 的規則表只談待辦與決議；重點目前仍是字串，M02 改物件形狀後再評估 |

### 1.5 對既有檔案的改動

| 檔案 | 改動 | 原因 |
|---|---|---|
| `backend/tests/test_hooks.py` | `test_postprocessors_run_in_order_and_failures_are_skipped` 把測試用的序號 300／200 改成 310／210 | 序號 200、300 是 K2 保留給 M01 的，外掛登記後同一序號不能再給別的函式（`add_postprocessor` 會丟 `ValueError`）。測試的目的（依序執行、失敗略過）不變 |
| `.env.example` | 新增 `DEDUP_SIM_THRESHOLD`（註解） | R-7、T-2 要求新變數寫進範本 |

## 2. 個別功能檢測

### 2.1 實際跑過的

本次工作環境**沒有網路**，無法安裝 `pydantic`、`pytest`、`fastapi`，也沒有 `node_modules`，所以**完整的 pytest／Vitest 沒有在這裡跑**（見 5 與 M01-001）。能做的驗證：

| 項目 | 方法 | 結果 |
|---|---|---|
| `test_validators.py` | 以一個只供本機驗證的極簡 pydantic／pytest 替身（約 100 行，不在交付物內）執行，`schemas.py` 與 `hooks.py` 都是專案原檔 | **86 passed、0 failed**（修正前曾有 3 項失敗，見第 3 節） |
| FAKE_LLM 樣本 | 把 `samples/fake_meeting.json` 的摘要與逐字稿丟進 200→300 | 3 條待辦的負責人與期限全部保留（小明／下週五、小華／這週、小華／null），2 條決議保留 |
| 語法 | `ast.parse` 檢查所有新增與修改的 Python 檔 | 通過 |
| 前端 | `tsc --noEmit` | 沒有 node_modules，只剩「找不到 react」類錯誤；新增檔案沒有型別錯誤本身（唯一與本模組有關的 2 個是缺 `react/jsx-runtime` 型別） |
| 效能 | 5,000 句逐字稿建立索引 | 約 0.3 秒；之後每個項目的查詢不到 1 毫秒 |

### 2.2 寫好、但需要在 Docker／CI 跑的

| 項目 | 內容 |
|---|---|
| `test_validation_plugin.py`（5 項） | 需要 FastAPI TestClient；仿照 `test_hooks.py` 的 `client` fixture |
| `Banner.test.tsx`（4 項） | 需要 Vitest、jsdom、Testing Library。第一次在 CI 跑時 2 項失敗，已修正（見 E8），修正後的版本尚待 CI 確認 |
| 既有 174 項後端測試 | 預期不受影響（已逐一檢查有碰到 `owner`、序號 200／300 的測試：只有上面 1.5 那一項需要改），**但沒有實際跑** |

建議指令（與 S0 相同，Docker 內）：`python -m pytest -q`；前端 `npm ci && npm run lint && npm run typecheck && npm test && npm run build && npm run test:zero-mod`。

### 2.3 測試對照規格書驗收

| 驗收 | 測試 |
|---|---|
| 1. 不在名單的負責人 → 未指定 | `test_verify_owner`（11 案例）、`test_postprocessor_200_unknown_owner_and_due_are_cleared` |
| 1. 逐字稿沒有的日期 → null；有的「下週五」→ 保留 | `test_verify_due`（20 案例）、`test_due_*` |
| 2. 相差 2 合併、相差 3 不合併 | `test_dedupe_source_gap_boundary`（0、1、2、3） |
| 2. 相似度剛好等於門檻合併、差一點不合併 | `test_dedupe_threshold_boundary_is_inclusive`（0.8 與 0.7999） |
| 2. 任一方來源為空略過條件 | `test_dedupe_missing_source_skips_the_source_condition` |
| 3. 橫幅只在 > 50% | `test_unverified_ratio`（含剛好 0.5）、`showUnverifiedBanner` 測試 |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理 |
|---|---|---|---|
| E1 | 「下週五」只抽到「下週」，沒有「週五」 | 中文數字轉換把「週五」的「五」轉成 `5` | 先統一「週」，再轉數字，且「週」後面的一個中文數字不轉 |
| E2 | 「兩個禮拜後」抽不到關鍵詞 | 正規化後變成 `2個週後`，regex 不認得中間的「個」 | 正規化時去掉數字與「週」之間的「個」 |
| E3 | `小明、小強` 對名單 `小明` 全部放行 | 整串字串「包含」名單裡的 `小明` | 多位負責人先拆開，逐一驗證（D-3） |
| E4 | 單字名字 `明` 對逐字稿放行 | 單一個中文字幾乎一定出現在逐字稿 | 單字只接受「說話者標籤剛好就是它」 |
| E5 | 中文數字遇到不認得的字（`一百`）丟 `KeyError` | 沒有防呆 | 不認得就原樣保留 |
| E6 | 沙箱無法 `pip install`／`npm ci` | 沒有網路 | 改用本機替身跑核心邏輯，並在報告與 issues 誠實標明未跑完整測試 |
| E7 | 看似會衝突：既有測試註冊序號 200／300 | K2 保留序號 | 改測試序號（1.5） |
| E8 | **CI 的 Vitest 有 2 項失敗**（`result.banner 槽位` 兩項：`expected undefined to be defined`、找不到 role `note`）；其餘 58 項通過 | 測試在 `beforeEach` 裡 `await import("./index")` 來登記槽位，但模組只會執行一次（匯入有快取）。第一個測試登記後，`afterEach` 的 `_restoreSlots` 把登記清掉，之後的測試再 import 只會拿到快取，不會重新登記，槽位是空的。**元件本身沒有錯，是測試的寫法錯** | 改成檔案頂端的靜態 `import "./index"`（載入時登記一次，快照在登記之後才拍）。同時刪掉「純文字渲染」那項測試：它只檢查沒有 `<script>`，而 React 本來就會跳脫文字，這項沒有驗證到任何有意義的行為；把「已登記 order 150」併入渲染測試（行為正確就代表有登記），並補上「剛好 50%、沒欄位、處理中都不渲染」。5 項 → 4 項 |

## 4. Code review（自我審查）

| # | 嚴重度 | 發現 | 處理 |
|---|---|---|---|
| CR-1 | 低 | 期限關鍵詞是各自獨立比對：逐字稿只要在不同地方各出現 `下週` 與 `週五`，LLM 的「下週五」就會保留；`下週` 也是 `下下週` 的子字串 | 符合規格「任一關鍵詞找不到即清除」的字面；若 M14 評估發現誤放行偏多，再收緊為「組合詞整串出現」。列入 M01-004 |
| CR-2 | 低 | 去重是 O(n²)，每次呼叫 `difflib` | 待辦、決議通常 < 30 項；已量測 200 項 < 0.01 秒（相似度判斷前先過來源條件） |
| CR-3 | 低 | 去重門檻 0.8 未經驗證；中文短句的 `difflib` 比值對換字敏感 | 環境變數可調；M14 校正（M01-002） |
| CR-4 | 中 | `db.get_result()` 目前沒有選 `origin`，M04 手動項目進來後 `unverified_ratio` 會把它們當成「來源未確認」 | 本模組已用 `row.get("origin")` 排除；M04 讓 `get_result` 帶出 `origin` 後自動生效，列入 M01-005 提醒 |
| CR-5 | 低 | `postprocess.validate_sources`（序號 100）只處理待辦與決議，M02 加入重點／待確認事項來源時要一併擴充 | 不屬於 M01；M02 的範圍（**已由 M02 解決**，2026-11-21） |
| CR-6 | 低（安全／隱私） | 驗證邏輯不寫日誌；例外由 hooks 隔離層只記錄擴充點名稱與例外類型；前端純文字渲染、無 `dangerouslySetInnerHTML`；環境變數只在讀取時解析且有範圍檢查 | 無需處理 |
| CR-7 | 低 | `verify_due` 把 `無／未定／N/A` 視為「沒有期限」直接清成 null | 合理（語意等同無期限），並有測試 |
| CR-8 | 低 | regex 都是線性（沒有巢狀量詞），逐字稿 5,000 句索引 0.3 秒 | 無需處理 |

## 5. 完成定義（§8.3）對照

| 項目 | 狀態 |
|---|---|
| ① 驗收條件全部通過 | ✅ 單元測試層級（本機替身）；整合層級待 Docker／CI |
| ② 後端有 pytest、前端有 Vitest | ✅ 已撰寫；完整執行待 CI |
| ③ 日誌與 `error_message` 不含逐字稿或摘要內容 | ✅ 本模組不寫日誌 |
| ④ 契約測試全綠 | ⏳ 待 CI（K3：沒有呼叫 `db.get_meeting(`，也沒有自寫 SQL） |
| ⑤ STATUS 標完成 | ➖ `docs/STATUS.md` 尚未建立（T-2 未指派） |
| ⑥ 對方在自己環境操作過 | ⏳ 待 hhyn07 用 `FAKE_LLM` 操作一次 |
