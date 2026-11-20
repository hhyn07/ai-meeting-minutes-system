# S0-A PR 2：拆資料層＋deps.py（契約 K3）

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0-db-deps`（**疊在 PR 1 的 `a/s0-routes-split` 上**；PR 1 合併後把 PR 2 的 base 改成 `main`） |
| 性質 | 資料層純搬移＋新增 `deps.py`；API 行為不變 |
| 動到共用檔 | 新增 `deps.py`（原規格書 §8.3 需 B 審核；2026-11-20 起改由 hhyn07 自行審核合併） |

## 1. 做了什麼

### 1.1 `db.py`（434 行）→ `db/` 套件

| 檔案 | 內容 |
|---|---|
| `db/core.py` | `connect()`、`now_iso()`、`PROCESSING`、`_src()`（來源欄位 -1 ↔ `None`，K5） |
| `db/meetings.py` | meetings 資料表：建立、查詢、列表、狀態、刪除、`repair_interrupted` |
| `db/transcript.py` | transcript_segments 與轉寫進度 |
| `db/summary.py` | summaries、action_items、decisions 的整批寫入與讀取（`save_summary`、`get_result`、`clear_summary`） |
| `db/items.py` | 待辦單項操作（`set_action_done`） |
| `db/__init__.py` | 重新匯出所有舊名稱（`db.xxx()` 呼叫端都不用改）；**暫時**保留舊的有序遷移（見 §1.3） |

### 1.2 新增 `app/deps.py`（契約 K3）

| 名稱 | 說明 |
|---|---|
| `Scope(owner_id=None)` | 資料範圍；`owner_id is None`＝不限 |
| `scope()` | 目前永遠回傳 `Scope()`（不限）；M17 登入後改為回傳目前使用者 |
| `require_meeting(meeting_id, idle=False, action="操作")` | 找不到或不在範圍內 → 404 `NOT_FOUND`；`idle=True` 且處理中 → 409 `INVALID_STATE`「會議處理中，無法{action}」 |

- 所有路由的 `_require()`、`_require_idle()` 改用 `require_meeting()`；`GET /api/meetings` 改為傳入 `owner_id=scope().owner_id`。
- `db.list_meetings()` 新增 `owner_id` 參數（`None`＝不限）。
- `routes/_shared.py` 只剩欄位驗證，函式改為公開名稱 `check_title`、`check_date`、`check_participants`（解決 S0A-002）。

**與規格書的差異：** 規格書寫的簽章是 `require_meeting(meeting_id, idle=False)`。我多加了 `action` 參數，用來產生和 v0.3 一模一樣的 409 訊息（「無法修改」「無法刪除」「無法刪除音檔」）。這是向後相容的擴充，PR 說明會請 B 確認。

### 1.3 為什麼舊遷移暫時留在 `db/__init__.py`

既有測試 `test_failed_migration_rolls_back` 用 `monkeypatch.setattr(db, "MIGRATIONS", …)` 替換遷移清單。如果把 `migrate()` 搬進 `core.py`，它會讀 `core.MIGRATIONS`，替換就失效，測試會因此失敗。為了讓本 PR **不改任何既有測試**，舊遷移先留在 `__init__.py`，等 PR 3 改成命名遷移時一起移走（S0A-005）。

## 2. 個別功能檢測

### 2.1 純搬移與相容性

| 檢測 | 方法 | 結果 |
|---|---|---|
| 函式內容沒被改動 | 以 AST 比對原 `db.py` 的 31 個函式與 `db/` 內同名函式 | ✅ 沒有遺漏、沒有多出、沒有重複；只有 2 個刻意變更：`list_meetings`（加 `owner_id`）、`_src`（只加 docstring） |
| 舊名稱都還在 | 原 `db.py` 頂層所有函式與常數，都能用 `db.<名稱>` 取得 | ✅ 35 個名稱全部存在（`test_old_db_names_still_available`） |
| OpenAPI 不變 | 完整 `/openapi.json` 與 v0.3（PR 1 之前）比對 | ✅ 逐位元組相同 |
| 錯誤訊息不變 | 處理中修改／刪除／刪音檔回 409 的完整回應、404 的完整回應 | ✅ 與 v0.3 相同（`test_api_messages_unchanged_after_switch_to_deps`） |

### 2.2 新增測試

| 測試檔 | 測試 | 檢測內容 | 結果 |
|---|---|---|---|
| `test_contract_access.py` | `test_contract_access` | **K3 契約測試（§10.2）**：掃描 `routes/`、`plugins/`，不得直接呼叫 `db.get_meeting(`、不得從 db 匯入 `get_meeting`；呼叫 `db.list_meetings(` 必須傳 `owner_id` | ✅ |
| | `test_detector_catches_violations` | 偵測器本身有效：違規寫法會被抓到，合法寫法（含端點函式本身叫 `get_meeting`）不會誤判 | ✅ |
| `test_deps.py` | `test_missing_meeting_is_404` | 找不到 → 404 | ✅ |
| | `test_idle_rejects_processing_with_action_in_message` ×3 | 3 種處理中狀態 × `idle=True` → 409 與正確訊息 | ✅ |
| | `test_not_idle_returns_processing_meeting` ×3 | `idle=False` 時處理中也能取得 | ✅ |
| | `test_idle_allows_finished_states` ×3 | done／failed／transcribed 可通過 `idle=True` | ✅ |
| | `test_restricted_scope_hides_meetings_of_other_owners` | 模擬 M17：範圍受限時，不屬於該擁有者的會議 → 404 | ✅ |
| | `test_scope_is_unrestricted_until_login_exists` | 目前 `scope()` 一律不限 | ✅ |
| | `test_api_messages_unchanged_after_switch_to_deps` | 見 §2.1 | ✅ |
| | `test_old_db_names_still_available` ×35 | 見 §2.1 | ✅ |
| | `test_list_meetings_scope_none_returns_all` | `owner_id=None` 時列出全部 | ✅ |

### 2.3 測試結果

| 環境 | 結果 |
|---|---|
| 本機（無 ffmpeg） | 112 passed、22 failed（22 個與 PR 1 相同：21 個缺 ffmpeg＋BL-001） |
| Docker（`python:3.11-slim`＋ffmpeg，指令見 [PR1 §2.4](PR1-routes-split.md)） | **133 passed、1 failed**（唯一失敗＝既有 bug BL-001）＝PR 1 的 82＋本 PR 新增 51 |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 拆完後檢查命名空間：`_BOOL_COLS` 無法用 `db._BOOL_COLS` 取得 | `__init__.py` 漏了重新匯出 | 補上匯出，並新增 `test_old_db_names_still_available` 防止再漏 | ✅ 已解決 |
| E2 | pyflakes 回報 `_src`、`_meeting_dict`、`_insert_segments` 匯入後未使用 | pyflakes 不認 `# noqa`；這些是為了相容而重新匯出的名稱 | 列進 `__all__`（附註說明它們是內部名稱） | ✅ 已解決 |
| E3 | pyflakes：`meetings_manage.delete_meeting` 的 `meeting` 變數未使用 | 原本留著是給 `_require_idle(meeting, …)` 用，改成 `require_meeting(idle=True)` 後就不需要了 | 改為只呼叫、不指派 | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 注意 | `require_meeting` 比規格書多一個 `action` 參數 | 向後相容；PR 說明請 B 確認，B 同意後更新契約文件 |
| CR-2 | 注意 | `db.list_meetings(owner_id=…)` 的篩選分支用到 `meetings.owner_id` 欄位，但這個欄位 PR 3 才會建立，所以目前**沒有測試涵蓋**這個分支 | 現在 `scope()` 永遠不限，不會走到這個分支。PR 3 建立欄位後補測試 → [S0A-007](issues.md) |
| CR-3 | 確認 | `services/pipeline.py` 仍直接呼叫 `db.get_meeting`（5 處） | 符合契約：K3 只規範 `routes/`、`plugins/`。背景工作不屬於任何請求，沒有使用者範圍可套 |
| CR-4 | 確認 | `db.count_queued()` 是跨會議查詢但沒有帶範圍 | 刻意如此：它是全站排隊容量的上限，不會回傳任何會議內容給使用者 |
| CR-5 | 注意 | `meetings_core` 以 `from ..deps import scope` 匯入函式名稱，所以測試中 `monkeypatch.setattr(deps, "scope", …)` 不會影響列表端點（`require_meeting` 會受影響，因為它在 `deps` 模組內呼叫） | 目前沒有影響。M17 是直接修改 `deps.scope` 的內容而不是重新綁定，所以實際行為正確；但 M17 寫測試時要注意 → [S0A-008](issues.md) |
| CR-6 | 確認 | `db/__init__.py` 的 `__all__` 列出底線開頭的名稱 | 刻意的，為了與舊 `db.py` 命名空間相容；已加註解 |
| CR-7 | 確認 | 日誌名稱不變：舊 `db.py` 是 `app.db`，`db/__init__.py` 與 `db/core.py` 也都是 `app.db` | OK |
| CR-8 | 小 | 路由檔裡 `from ..deps import …` 排在 `from ..services import …` 之後，不是字母順序 | 純樣式，不影響行為；之後加 isort 時一併整理 |
