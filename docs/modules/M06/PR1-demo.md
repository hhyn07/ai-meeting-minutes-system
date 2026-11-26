# M06 PR 1：示範模式

範圍：規格書 §5.8 全部（後端、前端、收尾步驟）。模組總覽、驗收對照、決定與驗證證據見 [README.md](README.md)；這份記錄做了什麼、過程中找到的問題與處理、自審。

## 檔案

**後端（新增）**

| 檔案 | 內容 |
|---|---|
| `app/db/demo.py` | `insert_demo_meeting()`：單一交易寫入會議（`done`、`is_demo = 1`）、逐字稿、摘要、待辦、決議，涵蓋 K1 全部欄位；`source_sec` 一律由該句 `start_sec` 回填，來源句不存在視為來源未確認（K5） |
| `app/services/demo.py` | `parse()`（容錯解析）、`read_data()`、`load_demo()`；`DemoUnavailable`；不匯入 FastAPI／pydantic |
| `app/routes/demo.py` | `GET`／`POST /api/demo` |
| `app/demo/demo_meeting.json`、`demo.mp3` | 內容與音檔 |
| `scripts/make_demo_audio.py` | 產生 `demo.mp3` |
| `tests/test_demo.py` | 70 項 |

**後端（修改，只加）：** `app/config.py`（`DEMO_MODE`）、`.env.example`。

**前端（全部新增）：** `modules/demo/` 底下 `index.ts`、`api.ts`、`useDemo.ts`、`LoadDemoButton.tsx`、`Parts.tsx`、`demoMeeting.ts`、`demoData.ts`、`mock.ts`、`demoMeeting.test.ts`、`demo.mock.test.ts`、`Demo.test.tsx`。

## 設計重點

- **載入是「複製」不是「引用」：** 每次呼叫產生新的 uuid、各自一份音檔副本、各自的資料列。三場示範會議之間沒有任何共用，所以刪除、編輯互不影響。
- **一個交易，要嘛全有要嘛全無：** 會議列寫入後若摘要寫入失敗，整個回滾並刪除已複製的音檔（`test_database_failure_rolls_back_everything_and_removes_the_audio`，故意讓第二次 `_text_items` 失敗，此時會議、逐字稿、摘要列都已寫入）。
- **容錯載入：** 未知欄位忽略、缺少的選用欄位用預設值、壞項目略過、沒有任何時間就當「沒有時間戳記」的會議載入、時間自動修成單調、清單裁到上限。唯一的硬性失敗是沒有可用逐字稿（那就不是「示範」）。
- **音檔檔名只接受示範資料夾內的單一檔名**（`../x.mp3`、絕對路徑、子資料夾、非音檔副檔名一律忽略），避免 JSON 被改動後讀到任意檔案。
- **日誌衛生（H-7）：** 只記錄句數、待辦數、「含音檔」；`test_logs_contain_no_transcript_or_summary_text` 檢查每一句逐字稿與概要都沒出現在日誌。`DemoUnavailable` 的訊息是固定字串，API 回應也不含檔案路徑（`test_route_reports_unavailable_data_without_leaking_details`）。

## 測試中找到的問題與處理

| # | 問題 | 怎麼發現 | 處理 |
|---|---|---|---|
| 1 | `_audio_source(5, …)`（非字串檔名）會 `TypeError` | 參數化測試 `test_audio_name_must_be_a_plain_file_in_the_demo_folder[5]` | 先檢查 `isinstance(name, str)`。實際上 `parse()` 已保證是字串或 `None`，但這個函式自己也該穩健 |
| 2 | 欄位涵蓋檢查把 `keep_audio`、`want_summary`、`has_timestamps`、`input_type` 判為「沒涵蓋」，因為示範想要的值剛好就是預設值 | 第一次跑契約測試 | 沒有放寬規則，而是把這四欄明確列入 `EXEMPT`，每個寫明「預設值就是示範要的值」。規則維持「不同於預設值，或明確承認」 |
| 3 | 音檔 59.17 秒，離規格上限 60 秒太近，不同 ffmpeg 版本的 mp3 padding 可能超標 | 第一次產生後 `ffprobe` | 淡出尾巴由 1.5 秒縮到 0.8 秒，總長 58.46 秒 |
| 4 | **變異驗證 M8（載入器不複製、直接共用原檔）真的把 `app/demo/demo.mp3` 刪掉了**（刪除會議會刪 `audio_path`），後續測試連環失敗 | 還原後的測試仍然紅燈 | 用腳本重新產生音檔並確認所有檔案與還原前相同。這同時證明「各自一份副本」的測試守護的是真實風險（D5）；之後的變異驗證前先備份 |
| 5 | 前端「三場內容各自獨立」測試是**空轉**的：`getMeeting` 回傳複本，改複本永遠影響不到別場，抓不到「共用同一物件」的 bug（變異 F4 是被別的測試誤打誤撞抓到） | 變異驗證時發現 F4 的失敗清單裡沒有這個測試 | 改成直接改 `liveMockMeeting()` 的記憶體物件，重新做 F4 變異，現在該測試會失敗 |
| 6 | `api.ts` 的 `TextItem` 匯入沒被用到（`declare module` 區塊內的名稱解析的是被擴充的模組本身） | `tsc --noUnusedLocals` | 移除匯入 |
| 7 | 第一次嘗試的前端 `Demo.test.tsx` 有一個依賴標題元素是 `h1` 還是 `h2` 的斷言，我無法在本機驗證，CI 上可能因 DOM 結構假設而誤報 | 自審 | 改成 `findAllByText(/成果展/)`，不依賴元素種類 |

## 檢測結果

詳細數字與「沒執行」的清單見 [README 的驗證證據](README.md#驗證證據)。摘要：

- `test_demo.py`：65 通過、5 跳過（HTTP，需要 httpx）、0 失敗；既有測試與動手前逐行相同。
- 後端變異驗證 9 種＋新欄位 1 種全部被抓到。
- 前端純邏輯 12 項通過；變異 5 種全部被抓到；`tsc --strict` 在 `modules/demo/` 0 錯誤；`esbuild` 語法全過。
- **沒執行：** 5 項 HTTP 測試、12 項元件測試、真實 pydantic、ESLint、`npm run build`、真瀏覽器。

## Code review（自審）

| 檢查項 | 結果 |
|---|---|
| K3：路由不直接呼叫 `db.get_meeting`／`list_meetings` | 符合（`test_demo_routes_pass_the_k3_access_contract` 用既有的靜態檢查函式驗證） |
| 競態 | 沒有共享的可變狀態：每次呼叫自己的 uuid、自己的檔案、自己的交易。同時兩個請求互不干擾；`.part` 檔名含會議 id，不會撞名 |
| 失敗路徑 | 音檔複製失敗→無音檔載入；資料庫失敗→回滾＋刪音檔＋例外往上拋（HTTP 500）；資料檔缺漏→`DEMO_UNAVAILABLE` |
| 資源 | 每次載入複製約 343 KB；**沒有上限**（見 I-4） |
| 安全 | `POST /api/demo` **沒有驗證**，任何人可呼叫並寫入資料與檔案。所以程式預設 `DEMO_MODE=false`、關閉時回 403。`.env.example` 預設 `true` 是規格要求，**對外部署必須改 false**（I-3）。音檔檔名限制為單一檔名；JSON 內容不會被當程式碼執行；日誌不含內容 |
| 前端 | 按鈕 `type="button"`（在表單內）；載入中停用；失敗顯示原因並可重試；狀態查詢失敗視為關閉且不快取；`useEffect` 以 `alive` 旗標避免卸載後 `setState` |
| 規格偏離 | 新增 `GET /api/demo`（D1）、`db/demo.py`（D3）、`scripts/make_demo_audio.py`（D4）、`result.banner`（D8）。都已寫進模組卡 |
| 未完成 | 無。規格的所有項目都已實作；驗證缺口是環境限制，不是功能缺口 |
