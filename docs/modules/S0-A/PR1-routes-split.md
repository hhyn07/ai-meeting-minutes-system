# S0-A PR 1：拆路由

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0-routes-split` |
| 性質 | 純搬移重構，不改任何端點行為 |
| 動到共用檔 | `main.py`（原規格書 §8.3 需 B 審核；2026-11-20 起改由 hhyn07 自行審核合併） |

## 1. 做了什麼

把 341 行的 `backend/app/routes/meetings.py` 依功能拆成 6 個路由模組＋1 個共用工具檔，`main.py` 改為自動掛載。

| 新檔案 | 端點 | 內容 |
|---|---|---|
| `routes/meetings_core.py` | `POST /api/meetings`、`GET /api/meetings`、`GET /api/meetings/{id}` | 建立（音檔／逐字稿）、列表、單場讀取 |
| `routes/meetings_manage.py` | `PATCH /api/meetings/{id}`、`DELETE /api/meetings/{id}`、`DELETE /api/meetings/{id}/audio` | 修改、刪除、只刪音檔 |
| `routes/pipeline_ctl.py` | `POST …/retry`、`POST …/summarize` | 失敗重試、補產生摘要 |
| `routes/items.py` | `PATCH …/action-items/{item_id}` | 待辦勾選 |
| `routes/export_routes.py` | `GET …/export.md`、`…/transcript.txt`、`…/transcript.srt` | 匯出與逐字稿下載 |
| `routes/health.py` | `GET /api/health` | 服務狀態 |
| `routes/_shared.py` | （無） | `_require`、`_require_idle`、`_check_title`、`_check_date`、`_check_participants`。底線開頭＝不會被當成路由模組掛載 |

**`main.py` 自動掛載規則（`include_route_modules`）：** 掃描 `app/routes/` 下所有模組，依檔名排序，跳過底線開頭的檔案，凡是定義了 `router`（`APIRouter`）就掛上。之後新增模組只要新增 `routes/<模組>.py`，不必改 `main.py`。

`_require` 在 PR 2 會換成 `deps.require_meeting()`（K3），屆時 `_shared.py` 只剩欄位驗證。

## 2. 個別功能檢測

### 2.1 「純搬移」證明

| 檢測 | 方法 | 結果 |
|---|---|---|
| 函式內容沒被改動 | 以 AST 比對原 `meetings.py` 的 23 個函式與新檔中同名函式 | ✅ 23 個全部相同；沒有遺漏、沒有多出、沒有重複定義 |
| OpenAPI 完全相同 | 改動前後各輸出一次完整 `/openapi.json`（含參數、回應模型、operationId）做 diff | ✅ 逐位元組相同 |
| 既有測試結果不變 | 改動前後各跑一次全部測試，比對通過／失敗清單 | ✅ 完全相同（51 過、22 失敗；失敗原因見 §3 E1、E2，與本次改動無關） |

### 2.2 各路由模組檢測（新增測試）

| 測試 | 檢測內容 | 結果 |
|---|---|---|
| `test_contract_openapi_snapshot`（新檔 `tests/test_contract_openapi_snapshot.py`） | 規格書 §10.2 契約測試：快照 `tests/snapshots/openapi_routes.json`（由改動前產生）裡的每個「路徑＋方法」都仍存在。允許之後的模組**新增**端點 | ✅ |
| `test_each_route_module_owns_its_endpoints` ×6（`tests/test_routes_split.py`） | 6 個路由模組各自只提供表 §1 列出的端點，一個不多一個不少 | ✅ 6/6 |
| `test_auto_mount_finds_all_route_modules_and_skips_private` | 自動掛載找得到全部 6 個模組，且不掛 `_shared` | ✅ |
| `test_no_endpoint_registered_twice_and_app_serves_exactly_these` | 模組之間沒有重複註冊同一端點；應用程式對外提供的端點恰好是 6 個模組的聯集 | ✅ |
| `test_retry_txt_download_and_delete_audio_without_ffmpeg` | 補覆蓋缺口（見下表）：用「貼上逐字稿」的會議走 retry、.txt 下載、刪音檔 | ✅ |

### 2.3 各模組的既有測試覆蓋（本機沒有 ffmpeg 的情況）

| 路由模組 | 端點被哪些「通過」的測試打到 | 覆蓋缺口與補法 |
|---|---|---|
| `meetings_core` | 建立（驗證錯誤、貼上 srt/vtt/txt、排隊上限）、列表、單場讀取、404 | 音檔建立路徑需 ffmpeg（E1） |
| `meetings_manage` | 修改、刪除、處理中 409 | 刪音檔**成功**路徑原本只在需 ffmpeg 的測試 → 已由新測試補上 |
| `pipeline_ctl` | `summarize` | `retry` 原本只在需 ffmpeg 的測試 → 已由新測試補上 |
| `items` | 勾選、別的 item_id 404 | 無 |
| `export_routes` | `export.md`、`transcript.srt`、`.txt` 的 404 | `.txt` **成功**路徑原本只在需 ffmpeg 的測試 → 已由新測試補上 |
| `health` | 金鑰設定狀態 | 無 |

**執行方式：**

```powershell
cd backend
.venv\Scripts\python -m pytest -q tests/test_contract_openapi_snapshot.py tests/test_routes_split.py
.venv\Scripts\python -m pytest -q
```

本機（沒有 ffmpeg）結果（2026-11-20）：新測試 10 passed；全部 61 passed、22 failed（22 個失敗與改動前相同）。

### 2.4 Docker 完整驗證（有 ffmpeg）

為了不在本機安裝 ffmpeg，用與正式映像相同的 `python:3.11-slim` 容器安裝 ffmpeg 後跑全部測試；本分支與 `main` 各跑一次對照。

| 對象 | FastAPI／Starlette | ffmpeg | 結果 |
|---|---|---|---|
| `main`（改動前） | 0.165.0／1.10.0 | 7.1.5 | 72 passed、**1 failed** |
| 本分支 | 0.165.0／1.10.0 | 7.1.5 | 82 passed、**1 failed** |

- 唯一的失敗在兩邊相同：`test_transcript_input_errors`（BL-001，既有 bug，與本 PR 無關）。
- 既有 62 個測試函式（參數化展開後 73 項）中，本機因缺 ffmpeg 跑不了的 21 個，在容器內**全部通過**。
- 本分支多出的 10 項＝本 PR 新增的測試，全部通過。

執行方式（在 repo 根目錄，Git Bash；`backend/` 以唯讀掛載，複製到容器內再跑，不會在本機留下檔案）：

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W)/backend:/src:ro" python:3.11-slim sh -c '
  apt-get update -qq >/dev/null && apt-get install -y -qq --no-install-recommends ffmpeg >/dev/null &&
  cp -r /src /work && cd /work && rm -rf .venv &&
  pip install -q --root-user-action=ignore -r requirements-dev.txt &&
  python -m pytest -q -p no:cacheprovider'
```

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 開工前跑基線測試：21 個測試 `FileNotFoundError: [WinError 2]` | 本機沒有安裝 ffmpeg；測試用 ffmpeg 產生測試音檔，`audio.py` 也呼叫 ffmpeg／ffprobe | 與本次重構無關。以「改動前後失敗清單相同」證明沒弄壞；新增不需 ffmpeg 的測試補足 retry／.txt／刪音檔的覆蓋；最後改在 Docker 容器內（有 ffmpeg）跑完整測試，21 個全部通過（§2.4） | ✅ 已解決（[S0A-001](issues.md)） |
| E2 | `test_transcript_input_errors`：預期 413，實際 400 | 新版 Starlette 的表單欄位上限 1 MB（`max_part_size`），比專案的 `MAX_TRANSCRIPT_KB`（2048 KB）小，請求在進到專案自己的大小檢查前就被擋下 | 與本次重構無關（基線就失敗），不混進 PR 1 | 移交 → [baseline/issues.md BL-001](../baseline/issues.md) |
| E3 | 新寫的 `test_no_endpoint_registered_twice` 失敗：從 `app.routes` 找不到任何 `APIRoute` | FastAPI 0.165 起，`include_router` 不再把路由攤平進 `app.routes`，而是包成內部類別 `_IncludedRouter` | 改用**公開的** `app.openapi()` 取得對外端點，不依賴 FastAPI 內部類別；重複註冊改由各模組的 `router.routes` 檢查 | ✅ 已解決 |
| E4 | 啟動 Docker Desktop（4.83.0）做 §2.4 驗證時跳出「An unexpected error occurred」並關閉。第一次：`initializing Inference manager … remove …\AppData\Local\Docker\run\dockerInference: The file cannot be accessed by the system`；刪掉後第二次：同樣錯誤換成 `…\AppData\Local\docker-secrets-engine\engine.sock` | 上次 Docker 未正常關閉，留下 2026/7/24 的 Unix socket 檔（Windows 上是無法開啟的 reparse point）。Docker 啟動時要先刪舊 socket，但 Windows 端刪不掉 | ① 按 **Quit**（**不要**按 Reset to factory defaults，那會清掉所有映像、容器、volume）；② Windows 的 `Remove-Item`、`del`、`fsutil reparsepoint delete` 都失敗（Error 1920）；③ **改從 WSL 刪除**：`wsl -d Ubuntu -- rm -f /mnt/c/Users/<使用者>/AppData/Local/docker-secrets-engine/engine.sock /mnt/c/Users/<使用者>/AppData/Local/Docker/run/dockerInference /mnt/c/Users/<使用者>/AppData/Local/Docker/run/dockerEthernetVfkit`；④ 重新啟動 Docker Desktop 即正常。找出所有殘留 socket：`Get-ChildItem <Docker 相關資料夾> -Recurse -Force -Attributes ReparsePoint` | ✅ 已解決（開發環境問題，非程式碼） |

## 4. Code review

審查範圍：本 PR 全部改動（6 個新路由檔、`_shared.py`、`main.py`、2 個新測試檔、快照）。

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 確認 | 路由比對順序從「單一檔案內的順序」變成「依檔名排序後的模組順序」。檢查所有路徑：沒有任何兩個端點的路徑樣式會互相搶比對（`/api/meetings/{meeting_id}` 只吃一層，不會吃到 `/audio`、`/retry` 等子路徑） | 本 PR 無影響。未來風險記在 [issues.md S0A-003](issues.md) |
| CR-2 | 建議 | 自動掛載時，任何一個路由模組匯入失敗會讓整個服務啟動失敗 | 對路由來說「啟動即失敗」比「默默少一組端點」好，維持現狀；`plugins/` 是否要隔離錯誤在 PR 4 決定 → [S0A-004](issues.md) |
| CR-3 | 小 | 各模組跨檔匯入底線開頭的私有函式（`from ._shared import _require`） | PR 2 以 `deps.require_meeting()` 取代 `_require`；欄位驗證函式屆時一併評估是否改成公開名稱 → [S0A-002](issues.md) |
| CR-4 | 確認 | 新測試沒有依賴 FastAPI 內部類別（E3 之後改用公開 API） | OK |
| CR-5 | 確認 | 沒有修改任何既有測試；`Dockerfile` 以 `COPY app ./app` 整個資料夾複製，新檔會被帶入映像 | OK |
| CR-6 | 注意 | `requirements.txt` 的 `fastapi>=0.115,<1` 範圍很寬：Docker（Python 3.11）與本機裝到的版本可能不同，E2、E3 都是新版行為差異造成 | 記在 [baseline/issues.md BL-002](../baseline/issues.md) |

**R-1（重試會清掉人工內容）不在本 PR 範圍**，`pipeline_ctl.retry_meeting` 行為原樣保留，由 M05 修正。
