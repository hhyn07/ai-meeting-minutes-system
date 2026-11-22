# M03 PR 1：音檔串流、播放器、來源跳轉

> 日期：2026-11-22。範圍與驗收見 [README.md](README.md)。

## 1. 做了什麼

### 1.1 新增檔案（沒有修改任何既有檔案）

| 檔案 | 內容 |
|---|---|
| `backend/app/services/rangefile.py` | `serve_file()`：單一 HTTP Range 的檔案串流（200／206／416、`If-Range`、HEAD、`ETag`、`Last-Modified`），只依賴 starlette；M18 分享音檔時共用 |
| `backend/app/routes/audio.py` | `GET`／`HEAD /api/meetings/{id}/audio`；經 `deps.require_meeting()`（K3）；音檔路徑必須在 `audio_dir()` 內（含符號連結檢查） |
| `backend/tests/test_rangefile.py` | 60 個測試：解析、各種範圍、416、`If-Range`、HEAD、空檔、檔案握把關閉、串流中途音檔被刪 |
| `backend/tests/test_audio_route.py` | 19 個測試：端點行為（真實 ffmpeg 音檔）、404 情境、路徑逃逸、處理中仍可播放、`scope` 隔離、錯誤與日誌不含路徑 |
| `backend/tests/test_audio_integration.py` | 4 個測試：與既有 `audio_available`、刪除音檔、刪除會議的整合 |
| `frontend/src/modules/audio/index.ts` | 只登記槽位（見 1.2） |
| `…/AudioPlayer.tsx` | 播放器：播放／暫停、倒退／快轉 10 秒、進度條、速度；手機寬度精簡列；`aria-label`、`role="alert"` |
| `…/PlayableRow.tsx` | 覆蓋基線句列：播放中底色、點句子或時間戳記跳轉播放；選取文字時不跳轉 |
| `…/FollowToggle.tsx` | 「跟隨播放位置」開關與自動捲動；使用者捲動後 5 秒內不自動捲動 |
| `…/seekHandler.ts`、`playback.ts`、`api.ts` | 跳轉處理器、純函式與播放狀態 store、音檔網址（可被 Mock／M18 替換） |
| `…/mock.ts` | Mock 模式（`npm run dev:mock`）：瀏覽器內產生測試音檔，`demo-done` 可播放 |
| `…/*.test.ts(x)` | `playback.test.ts`、`audio.mock.test.ts`、`AudioPlayer.test.tsx`（元件與整合） |
| `docs/modules/M03/` | 本資料夾 |

### 1.2 前端槽位登記

| 槽位 | id（order／priority） | 說明 |
|---|---|---|
| `result.topbar` | `audioPlayer`（100） | `meeting.audio_available` 時顯示 |
| `result.jumpHandlers` | `audioSeek`（200） | 基線處理器（100）先切分頁並標亮，再從該句 `start_sec` 播放 |
| `result.transcript.row` | `row`（100，priority 10） | 可播放（有音檔、音檔輸入、有時間戳記）時覆蓋基線句列 |
| `result.transcript.toolbar` | `followToggle`（200） | 同上條件 |

## 2. 設計決定

| # | 決定 | 理由 |
|---|---|---|
| D1 | 「目前播到哪一句」放在小型外部 store（`playback.ts`），每列只訂閱「我是不是目前這一句」的布林值 | 避免 1000 句逐字稿每次換句全部重繪（S0B-008 的疑慮） |
| D2 | `ResultContext.currentSec` 最多每秒更新 1 次（外加跳轉、暫停、結束時立即更新）；播放器內部對外發布位置 ≤ 4 次／秒 | 規格要求 ≤ 4 次／秒；`currentSec` 一變整個結果頁都會重繪，所以取下限。取捨見 M03-005 |
| D3 | 可播放條件＝`audio_available && has_timestamps && input_type === "audio"` | K5：無時間戳記的會議只以 `#編號` 定位、不播放 |
| D4 | 播放起點用該句 `start_sec`（找得到 `source_idx` 時），找不到才退回 `source_sec`；來源未確認不跳轉 | 規格 O-8：驗收改為「起點＝該句 `start_sec`」；模型時間戳記本身有數秒誤差是已知限制 |
| D5 | 路由只做多段 Range 的「忽略 Range、回整份」，不支援 multipart/byteranges | RFC 9110 允許；`<audio>` 只送單一範圍 |
| D6 | 處理中（`queued`／`transcribing`／`summarizing`）的會議也可播放 | 音檔在轉寫前就已存在，使用者可邊等邊聽 |
| D7 | 音檔路徑不在 `audio_dir()` 內、或不存在，一律 404 並用同一句訊息 | 縱深防禦：資料庫被竄改也不能串流任意檔案；不洩漏路徑與原因 |
| D8 | `Cache-Control: private, no-cache`、`X-Content-Type-Options: nosniff`；副檔名對照表之外用 `application/octet-stream` | 音檔可被使用者刪除，必須每次確認；避免 MIME 嗅探 |
| D9 | 不修改 `nginx.conf` | 規格預期單純 `proxy_pass` 會轉送 `Range`；改為「驗收時實測」（M03-003），不預先改共用檔 |

## 3. 發生的錯誤與處理方式

| # | 問題 | 處理 |
|---|---|---|
| E1 | 沙箱沒有 `fastapi`、`vitest`、`jsdom`、`@testing-library`，且 Bash 沒有網路（pip／npm 被拒），無法安裝 | 不嘗試安裝。後端：用極簡 FastAPI 替身（只供沙箱，**不在交付 zip**）執行 `routes/audio.py` 的測試；前端：用 esbuild 打包純邏輯測試，搭配極簡 vitest 替身執行；元件測試無法執行（見 4.2） |
| E2 | 用 esbuild 打包前端測試時，`import.meta.glob`、`import.meta.env` 在 Node 下不存在 | 以 `--define` 轉成沙箱內的替身常數；只影響沙箱執行方式，不影響原始碼 |
| E3 | 沙箱的 `tsc` 沒有 `@types/react`，完整型別檢查無法執行 | 用最小型別替身檢查 `modules/audio/index.ts`、`mock.ts` 及其相依檔。唯一的錯誤全是替身太簡化造成（事件參數隱含 `any`、`createContext` 的初始值型別），沒有邏輯上的型別錯誤；**這不能取代 CI 的 `npm run typecheck`** |

## 4. 個別功能檢測

### 4.1 已執行（觀察到的結果）

| 項目 | 指令／方式 | 結果 |
|---|---|---|
| `rangefile` 單元測試 | `cd backend && python -m pytest tests/test_rangefile.py -q` | **60 passed**（真實 starlette 1.7，無替身） |
| 音檔路由測試 | 同上，但 `fastapi` 以替身取代 | **19 passed**（含真實 ffmpeg 產生的 wav／mp3、真實 sqlite） |
| 前端純邏輯測試 | esbuild 打包＋vitest 替身 | `playback.test.ts` **22/22**、`audio.mock.test.ts` **4/4** |
| 型別檢查（替身） | `tsc -p`（最小 react 型別） | 無邏輯型別錯誤（見 E3） |
| 真實 HTTP 伺服器 | 4.3 | Range 206、416、404、HEAD 皆符合預期 |

### 4.2 沒有執行（需要在有網路的環境／CI 執行）

| 項目 | 原因 | 在你的機器上的指令 |
|---|---|---|
| `AudioPlayer.test.tsx`（33 個 `it`，含 `it.each` 展開） | 需要 vitest＋jsdom＋testing-library | `cd frontend && npm ci && npm test` |
| `test_audio_integration.py`（4 個） | 需要真正的 `app.main`（FastAPI） | `cd backend && pip install -r requirements-dev.txt && python -m pytest -q` |
| 既有全部後端測試、OpenAPI 快照、`test_routes_split`、`test_contract_access` | 同上。**預期不受影響**：快照只檢查「既有路徑＋方法仍存在」，`DELETE …/audio` 仍在；`test_contract_access` 掃描 `routes/`，`audio.py` 只用 `require_meeting` | 同上 |
| `npm run lint`、`typecheck`、`build`、`test:zero-mod` | 同 E1 | `cd frontend && npm run lint && npm run typecheck && npm run build && npm run test:zero-mod` |
| nginx 代理是否轉送 `Range`（驗收 4 的最後一哩） | 沙箱沒有 nginx／Docker | `docker compose up -d --build`，上傳一個音檔會議後：`curl -s -D- -o /dev/null -H "Range: bytes=0-99" http://localhost:8080/api/meetings/<ID>/audio`，預期 `206` 與 `Content-Range: bytes 0-99/…` |
| 瀏覽器實測：拖曳進度、手機寬度、鍵盤操作、點來源標籤的捲動與播放 | 沒有可跑的前端開發環境 | `npm run dev:mock`，開 `/meetings/demo-done`，依 [README.md](README.md) 驗收表操作 |

### 4.3 真實 HTTP 驗證（uvicorn＋curl，音檔 264,678 位元組）

| 請求 | 觀察到的回應 |
|---|---|
| `GET` | `200`、`Accept-Ranges: bytes`、`Content-Type: audio/wav`、`Content-Length: 264678`、`ETag`、`Cache-Control: private, no-cache` |
| `GET` ＋ `Range: bytes=1000-1999` | `206`、`Content-Range: bytes 1000-1999/264678`、`Content-Length: 1000`；內容與完整檔案的對應區段**逐位元組相同** |
| `GET` ＋ `Range: bytes=99999999-` | `416`、`Content-Range: bytes */264678`、K10 格式 `RANGE_NOT_SATISFIABLE` |
| `GET` 不存在的會議 | `404`、`{"error":{"code":"NOT_FOUND",…}}` |
| `HEAD` | `200`、同樣的標頭、沒有內容 |

註：這次是以 FastAPI 替身提供同一個 `routes/audio.py`，所以驗證的是 `rangefile` 與路由函式的真實 HTTP 行為，不是 FastAPI 本身的路由層。

### 4.4 錯誤與邊界覆蓋（後端）

| 類別 | 案例 |
|---|---|
| Range 語法 | `a-b`、`a-`、`-n`、`-n` 超過檔案大小、結尾超出檔案、起點＝檔案大小、`-0`、起點 > 終點、非 bytes 單位、多段、非數字、超長數字 |
| 檔案狀態 | 空檔、檔案不存在、檔案在串流途中被刪除（仍完整送完）、每種回應後檔案握把都已關閉 |
| 權限／安全 | 資料庫路徑指向音檔資料夾外、符號連結指向外部、`scope` 限制其他擁有者、錯誤與日誌不含伺服器路徑 |
| 業務狀態 | 逐字稿輸入、音檔已刪除（`audio_path` 清空）、處理中、未知會議 |

## 5. Code review（自我審查，依專案流程）

| # | 面向 | 發現 | 處理 |
|---|---|---|---|
| R1 | 安全 | 路徑穿越、符號連結逃逸 | 已處理（D7）並有測試 |
| R2 | 安全 | 隱私：錯誤與日誌不得含路徑（H-7） | 已處理，日誌只記會議 id；有測試 |
| R3 | 資源 | 檔案握把：回應被建立後、串流開始前連線中斷，檔案要等垃圾回收才關閉 | 低風險，登記 M03-004 |
| R4 | 效能 | `currentSec` 更新使整個結果頁每秒重繪一次 | 已降到每秒 1 次；登記 M03-005 |
| R5 | 競態 | 檢查檔案存在後、開啟前被刪除 | 路由已把 `FileNotFoundError` 轉成 404；串流中途被刪不影響已開啟的握把（有測試） |
| R6 | 可靠性 | MediaRecorder 的 webm 常沒有長度（`Infinity`） | 播放器改用後端量到的 `duration_sec`（有測試） |
| R7 | 可及性 | 互動元素鍵盤可用、有 `aria-label`、錯誤 `role="alert"`；使用者在輸入欄位按方向鍵不算捲動 | 已處理（有測試，待 CI 執行） |
| R8 | 相容性 | `autoplay` 被瀏覽器阻擋；`play()` 被後續跳轉打斷（`AbortError`） | 前者提示按播放鍵；後者不算錯誤（有測試，待 CI 執行） |
