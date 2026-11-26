# M06　示範模式

規格：根目錄 [README.md](../../../README.md) §5.8。狀態：**程式與測試完成；真實 FastAPI 的 HTTP 層（5 項測試）、前端元件測試（`Demo.test.tsx`，12 項，vitest／jsdom）、ESLint、`npm run build`、真瀏覽器都尚未在真環境執行**（見「驗證證據」，請以 CI 為準）。

一鍵載入一場內建的自編會議：逐字稿 46 句（4 位說話者）、概要、重點、待確認事項、待辦、決議，附 58 秒的自編合成音檔。**不呼叫 Gemini、不需要金鑰。**

## 驗收（§5.8）

| # | 驗收 | 結果 | 證據 |
|---|---|---|---|
| 1 | 沒有金鑰、`FAKE_LLM` 關閉，一鍵載入後可完整操作：檢視、點來源、編輯、匯出、刪除 | 通過（資料層與路由函式）；**HTTP 端到端未執行** | `test_load_creates_a_done_demo_meeting_without_any_key`、`test_sources_are_resolved_by_the_server_k5`、`test_editing_a_demo_item_works_through_the_m04_data_layer`、`test_export_model_includes_every_section`、`test_delete…`（見驗收 3）。HTTP 全流程：`test_http_acceptance_1_full_operation_without_a_key`（已寫好，需 httpx，**跳過**） |
| 2 | 契約測試 `test_contract_demo_fixture`：示範資料通過 `MeetingOut` 驗證與所有已註冊後處理器；任何模組新增欄位而示範資料沒跟上，測試會失敗 | 通過（在手寫的 pydantic／FastAPI 替身上，**真實 pydantic 未執行**）；欄位涵蓋檢查只用 SQLite，**已用真實 SQLite 執行** | 見下方「契約測試怎麼運作」。變異驗證：改壞資料 6 種、新增欄位 1 種，測試都變紅 |
| 3 | 載入 3 次得到 3 場獨立會議；刪除其中一場不影響其他 | 通過（資料層、Mock）；HTTP 版未執行 | `test_three_loads_give_three_independent_meetings_and_delete_is_isolated`（含音檔各一份、級聯刪除、改一場不動另一場）、`demo.mock.test.ts`。HTTP 版：`test_http_acceptance_3_three_loads_are_independent`（跳過） |

## 新增與修改的檔案

| 檔案 | 說明 |
|---|---|
| `backend/app/routes/demo.py` | `GET`／`POST /api/demo`（規格列的 `routes/demo.py`） |
| `backend/app/services/demo.py` | 容錯載入器、複製音檔、`load_demo()`（規格列的 `services/demo.py`）。**不匯入 FastAPI 與 pydantic**，可單獨測試 |
| `backend/app/db/demo.py` | **規格沒列，我加的**：單一交易寫入會議＋逐字稿＋摘要＋待辦＋決議（原因見 D3） |
| `backend/app/demo/demo_meeting.json` | 示範內容（規格列的 `demo/demo_meeting.json`） |
| `backend/app/demo/demo.mp3` | 58.46 秒、343 KB、自編合成短曲（規格的可選項） |
| `backend/scripts/make_demo_audio.py` | **規格沒列，我加的**：產生 `demo.mp3` 的腳本（只用標準函式庫＋ffmpeg），讓「自編」可追溯、可重現 |
| `backend/tests/test_demo.py` | 70 項（規格列的 `tests/test_demo.py`） |
| `frontend/src/modules/demo/` | `index.ts`（槽位）、`api.ts`、`useDemo.ts`、`LoadDemoButton.tsx`、`Parts.tsx`、`demoMeeting.ts`、`demoData.ts`、`mock.ts`，以及三支測試 |
| `backend/app/config.py`、`.env.example` | **只加** `DEMO_MODE`，詳見[契約變更](../../changes/2026-11-25-m06-demo-mode.md) |

前端沒有修改任何共用檔。後端除 `config.py`、`.env.example` 外沒有修改任何既有檔案（`main.py` 自動掛載 `routes/` 底下的路由，不必改）。

## 內容（刻意設計的情境）

| 項目 | 數量與設計 |
|---|---|
| 逐字稿 | 46 句、4 位說話者（小美、小明、小華、阿傑）、有時間戳記；最後一句 57.2 秒結束，在音檔長度內 |
| 概要 | 1 段 |
| 重點 | 4 條，都有來源 |
| 待確認事項 | 4 項，都有來源 |
| 待辦 | 6 項：**2 條有期限**（「三天內」「兩週內」，載入時換算成 `due_date`）、**1 條來源未確認**（負責人「未指定」）、**1 條已完成** |
| 決議 | 3 項，都有來源 |

「來源未確認」那條待辦刻意不填來源，用來示範 K5 的顯示（逐字稿裡其實有一句相關的話，但讓它保持未確認）。期限用「三天內」「兩週內」這種相對於會議日的說法，而不是「下週五」，所以不論哪天載入，期限與 `due_date` 都一致。

### 各模組欄位的涵蓋（收尾步驟）

| 模組 | 示範資料涵蓋 |
|---|---|
| M01 | 負責人都在參與者內或為「未指定」、期限字樣都在逐字稿找得到、沒有重複項目、來源句都存在；`unverified_ratio` 1/9 ≈ 0.11，不會出現「來源未確認過多」橫幅 |
| M02 | `open_questions` 4 項含來源；重點含來源 |
| M03 | 有音檔（`input_type = audio`、`keep_audio`、`duration_sec`），播放器與 Range 串流可用；點來源會跳轉並播放 |
| M04 | `due_date`、`is_done`、`origin = ai`、`edited_by_user = 0`、`is_new = 0`（人工編輯後才會變動） |
| M05 | `summaries.generated_at` 已填，重新生成可以判斷過時；沒有金鑰時按「重新產生」會失敗但**不動資料**（`test_http_regenerate_without_key…`） |

## 契約測試怎麼運作

規格要求「任何模組新增欄位而示範資料沒跟上，這支測試會失敗」。實作成兩層（測試名稱都以 `test_contract_demo_fixture` 開頭，`-k test_contract_demo_fixture` 可一次選到）：

1. **欄位涵蓋（只用 SQLite）：** 逐一檢查 `meetings`、`transcript_segments`、`summaries`、`action_items`、`decisions` 的**每一個資料庫欄位**，示範會議的列必須有「不同於預設值」的值。不涵蓋的欄位必須列在測試檔的 `EXEMPT`，**並寫明原因**（例：`transcript_edited_at`：M08 編輯逐字稿時才寫入）。新模組新增欄位時只有兩條路：讓示範資料涵蓋它，或在 `EXEMPT` 寫明為什麼不需要——不會悄悄通過。`test_contract_gap_detector_catches_a_new_column` 用 `ALTER TABLE` 新增欄位驗證偵測器本身有效；`test_contract_exempt_list_has_no_stale_entries` 防止 `EXEMPT` 積累已不存在的欄位。
2. **回應與後處理（需要 pydantic、fastapi）：** ① `GET /meetings/{id}` 的回應通過 `MeetingOut`，且模型的每個欄位（含擴充點加的）都出現；② 把示範摘要丟進**整條已登記的後處理器鏈**，輸出必須與輸入**完全相同**（沒有項目被丟棄、改負責人、改期限或改來源）。測試會先確認鏈裡有序號 100、200、300——因為 `load_plugins` 匯入失敗只會記錄並略過，沒這個檢查，外掛壞掉時測試會「空鏈通過」。

## API

| 方法與路徑 | 成功 | 失敗 |
|---|---|---|
| `GET /api/demo` | 200 `{"enabled": bool}`（`DEMO_MODE` 的值，永遠可呼叫） | — |
| `POST /api/demo` | 201 `{"id", "status": "done"}`；每次一場全新的會議 | 403 `DEMO_DISABLED`（`DEMO_MODE` 沒開）、500 `DEMO_UNAVAILABLE`（內建資料無法載入） |

`DEMO_DISABLED`、`DEMO_UNAVAILABLE` 是 M06 新增的錯誤代碼（K10：寫在模組卡，沒有改動既有代碼）。`POST` 忽略請求內容。`DEMO_MODE` 在**呼叫時**才讀取（與其他設定一致），所以測試與重新啟動前後都以最新值為準。

## 前端槽位

| 槽位 | id（order） | 說明 |
|---|---|---|
| `list.empty` | demo（100） | 列表空狀態的「載入示範會議」；有套用篩選時不顯示（D7） |
| `new.options` | demo（900） | 新增頁的「載入示範會議」；按鈕是 `type="button"`，不會送出表單 |
| `list.rowBadges` | demo（50） | 「示範」徽章（`meeting.is_demo`） |
| `result.banner` | demo（950） | **規格沒要求，我加的**（D8）：說明這是示範資料、音檔是合成音 |

按鈕只在 `GET /api/demo` 回 `enabled: true` 時出現；問失敗視為沒開（寧可沒有按鈕，也不要按了會失敗的按鈕），失敗不快取。載入中按鈕停用，防連點（每點一次多一場會議）。移除 `frontend/src/modules/demo/` 後，後端的 `POST /api/demo` 仍在，只是畫面上沒有入口。

## 決定（規格沒寫死、我選了的）

| # | 決定 | 原因與代價 |
|---|---|---|
| D1 | 新增 `GET /api/demo` | 前端必須知道 `DEMO_MODE` 才能決定顯示按鈕。擴充 `/api/health`（共用檔）要動既有契約；新增模組自己的端點不用。代價：規格只列了 `POST`，多一個端點 |
| D2 | 沒開 `DEMO_MODE` 時 `POST` 回 **403 `DEMO_DISABLED`**，不是 404 | 路由永遠掛載、呼叫時才檢查設定（與其他設定一致，方便測試覆寫）。403＋明確訊息比「404 找不到」更容易排查 |
| D3 | 自己寫資料層 `db/demo.py`，不改 `db.create_meeting()`／`save_summary()` | 這兩個是 S0 的共用函式：`create_meeting` 一律建立 `queued`、沒有 `is_demo` 參數；`save_summary` 不寫 `due_date`、`origin`、`is_new`、`edited_by_user`。比照 `db/editing.py`（M04）、`db/regenerate.py`（M05）在模組自己的檔案裡寫入。代價：欄位清單在這裡又複製一份——所以才需要欄位涵蓋的契約測試 |
| D4 | 音檔是**合成短曲，不是語音** | 沙箱與 CI 都沒有語音合成，也不能用他人錄音。用標準函式庫合成 24 小節原創曲子（C 大調、每小節旋律不同，拖曳進度時聽得出位置），腳本放進 repo。**內容與逐字稿不對應**，橫幅已說明。若要換成自錄的語音，替換 `demo.mp3`（同檔名）並更新 JSON 的 `duration_sec` 即可，`test_demo_audio_is_30_to_60_seconds` 會檢查長度 |
| D5 | 每次載入**複製一份音檔**到 `AUDIO_DIR`，不共用原檔 | 刪除會議會刪音檔、孤兒清理會刪未被引用的檔案；共用的話刪一場就毀掉原始範例（我的變異驗證 M8 真的把 `demo.mp3` 刪掉了）。先寫 `.part` 再 rename；複製失敗（磁碟滿）改為沒有音檔的示範會議，不讓整個載入失敗 |
| D6 | 會議日期＝載入當天；期限以 `due_in_days` 相對換算，用「三天內」「兩週內」而非「下週五」 | 「下週五」要算星期幾才一致；相對天數不論哪天載入都一致 |
| D7 | `list.empty` 在有套用篩選時不顯示 | 「沒有符合條件的會議」不是「還沒有任何會議」，在那裡出現示範按鈕令人困惑 |
| D8 | 加了 `result.banner` 說明橫幅 | 規格只要求徽章。但音檔是合成音，沒有說明的話，點來源聽到曲子會讓人以為壞了 |
| D9 | 契約測試用「欄位涵蓋＋`EXEMPT` 寫明原因」＋「後處理器鏈輸出不變」 | 見上一節。另一種做法是「每個欄位都不得為預設值」，但有些欄位（`edited_by_user`）本來就只由使用者動作改變，硬塞值會讓示範資料不真實 |
| D10 | 載入器容錯並**裁到產品上限**（重點 ≤ 7、待確認事項 ≤ 5、文字 ≤ 500…） | 規格要求容錯。上限與 M04 的 `edit_rules` 一致（`test_limits_match_the_modules_they_mirror` 比對），否則示範資料可能在使用者第一次編輯時被驗證擋下 |
| D11 | 逐字稿每句約 1.2 秒 | 規格要求 ≥ 40 句、音檔 30～60 秒；兩者相乘就是每句一秒多。語速不寫實，但音檔本來就不是語音（D4）。時間依字數比例分配 |
| D12 | 載入時寫入 `owner_id = deps.scope().owner_id` | 現在是 `None`。M17 登入啟用後，示範會議自動屬於載入的人，不必回頭改 M06（`test_route_uses_the_request_scope`、`test_owner_id_is_written_for_future_login`） |
| D13 | 前端 Mock 內嵌一份 `demoData.ts`（逐字複製後端 JSON），由後端測試比對 | 前端的 Docker 建置內容只有 `frontend/`，讀不到後端檔案；`src` 也不能用 `node:fs`（沒有 `@types/node`）。`test_frontend_demo_data_matches_the_backend_fixture` 防止漂移 |
| D14 | Mock 的 `POST /api/demo` 先呼叫基線的 `POST /api/meetings` 建立會議，再用 `liveMockMeeting()` 換成示範內容 | 不修改共用的 Mock 檔，列表、刪除、其他模組的 Mock 照常運作 |

## 動到的共用檔

只有 `backend/app/config.py`（新增 `DEMO_MODE`）與 `.env.example`（新增 `DEMO_MODE=true`），都是只加不改。詳見[契約變更](../../changes/2026-11-25-m06-demo-mode.md)。**`.env.example` 預設 `DEMO_MODE=true` 是規格要求；任何對外開放的部署必須改成 `false`**（見 [issues](issues.md) I-3）。

## 驗證證據

**在沙箱實際執行過的（沙箱沒有 pytest、pydantic、fastapi、httpx、vitest、jsdom，也無法安裝）：**

| 項目 | 結果 |
|---|---|
| 自製的最小 pytest 相容執行器 | 先對既有測試驗證：`test_merge` 33、`test_contract_locks` 7、`test_contract_access` 2，與 M05 文件記載的數字相同 |
| `test_demo.py` | **65 通過、5 跳過、0 失敗。** 跳過的 5 項是需要 httpx 的 HTTP 測試。其中資料檔、容錯解析、載入器與資料層、欄位涵蓋契約、路由函式直接呼叫都在真實 SQLite 與檔案系統上執行；**`MeetingOut` 驗證與後處理器鏈那幾項是在我手寫的 pydantic／FastAPI 最小替身上執行，不等於真實 pydantic**（`/tmp` 裡，沒有交付） |
| 既有後端測試 | 與動手前逐行比對，結果相同（差異只來自我新增的 starlette 替身：`test_contract_openapi_snapshot` 現在能跑並通過，順便證實 `/api/demo` 已掛載、既有端點都在） |
| **變異驗證（後端）** | 改壞資料並確認測試變紅：負責人不在逐字稿／期限字樣不在逐字稿／重複決議／逐字稿不足 40 句／沒有來源未確認的待辦／來源句編號超界；改壞載入器：`due_in_days` 不換算、音檔不複製（共用原檔）、`is_demo` 沒寫入。另外新增欄位驗證偵測器有效。**全部被抓到** |
| 音檔 | `ffprobe`：58.46 秒、mp3、單聲道 48 kbps；`volumedetect`：平均 −17.2 dB、峰值 −3.5 dB（不是靜音、沒有爆音） |
| 前端語法 | `esbuild` 檢查 `modules/demo/` 全部 11 個檔案，通過 |
| 前端型別 | `tsc --strict --noUnusedLocals`，react／react-router／vitest 以最小型別替身代替：`modules/demo/` 底下 **0 錯誤**（過程抓到一個沒用到的匯入，已修） |
| 前端純邏輯測試 | `demoMeeting.test.ts` 6 項、`demo.mock.test.ts` 6 項，用 esbuild 打包＋最小 vitest 替身**全部通過**。變異驗證 5 種（標題後綴、期限差一天、來源秒數、共用物件、忽略停用旗標）都被抓到；過程中發現並修正一個空轉的測試（見 PR 文件） |

**沒有執行（請以 CI 為準）：**

| 項目 | 原因 | 最可能紅燈的位置 |
|---|---|---|
| `test_demo.py` 的 5 項 HTTP 測試 | 沒有 httpx | 音檔 `Range` 回 206 的斷言、`PATCH` 的欄位名稱、`/regenerate` 的 202 狀態碼——都是照既有路由與測試的寫法推得，沒有實際呼叫 |
| 真實 pydantic 下的 `MeetingOut`／後處理器鏈測試 | 沒有 pydantic | 我的替身比真實 pydantic 寬鬆（例如不檢查額外欄位的型別細節），真實 pydantic 若更嚴格可能在 `MeetingOut` 驗證揪出欄位型別問題 |
| `Demo.test.tsx`（12 項） | 沒有 jsdom、testing-library | 以文字找元件的斷言（「還沒有任何會議」「沒有符合條件的會議」「新增會議記錄」是照既有頁面的字串寫的）、`getByLabelText(/狀態/)` |
| ESLint、`npm run build`、全專案 `tsc` | 沒有依賴 | — |
| `zero-mod-check`（零修改擴充驗收） | 腳本需要 git，沙箱不是 git 倉庫 | 我人工清點：前端沒有修改任何既有檔案；後端只改 `config.py`、`.env.example` |
| 真瀏覽器操作、螢幕截圖 | 沒有瀏覽器 | — |

## 交接

- **後續模組新增資料庫欄位時**，`test_contract_demo_fixture_covers_every_database_column` 會失敗並列出欄位名稱：改 `demo_meeting.json`＋`db/demo.py` 讓示範資料涵蓋，或在 `EXEMPT` 寫明原因。目前 `EXEMPT` 裡有幾筆是「等某模組完成後可改為涵蓋」：`template`（M07）、`transcript_edited_at`／`edited`／`original_text`（M08）、`series_id`（M16）、`owner_id`（M17）。
- **M13a**（期限）：`action_items.due_date` 已有值；若新增後處理規則驗證期限，契約測試會在示範資料不符合時失敗。
- **M17**（登入）：`routes/demo.py` 已用 `deps.scope().owner_id`；上線時務必設 `DEMO_MODE=false` 或加驗證（I-3）。
- **換成自錄音檔**：替換 `backend/app/demo/demo.mp3` 與 JSON 的 `duration_sec`，並讓逐字稿時間對得上錄音；`demoData.ts` 要同步（D13）。
