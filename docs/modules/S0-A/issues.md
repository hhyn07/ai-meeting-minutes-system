# S0-A 待解決問題

狀態：🔴 未處理｜🟡 處理中｜🟢 已解決｜➡️ 移交。問題解決後**不刪除**，改狀態並在「處理紀錄」寫下怎麼解決的。

| # | 問題 | 狀態 | 預計處理 |
|---|---|---|---|
| S0A-001 | 本機缺 ffmpeg，21 個既有測試無法執行，S0-A 驗收「62 個測試全數通過」無法在本機證明 | 🟢 | 已改用 Docker 容器驗證（見處理紀錄） |
| S0A-002 | 路由模組跨檔匯入 `_shared` 的私有函式 | 🟢 | PR 2 已解決（見處理紀錄） |
| S0A-003 | 自動掛載依檔名排序：未來若有模組新增 `GET /api/meetings/<固定字>` 這類單層路徑，可能被 `meetings_core` 的 `/api/meetings/{meeting_id}` 先比對到 | 🟢 | 寫進契約文件提醒；或加測試檢查 `/api/meetings/` 下不得新增單層固定路徑 |
| S0A-004 | `plugins/` 匯入失敗時要讓服務啟動失敗，還是略過並記錄日誌 | 🟢 | PR 4 決定：略過並記錄（見處理紀錄） |
| S0A-005 | `test_core.py:450` 直接替換 `db.MIGRATIONS`，改成命名遷移後一定要改寫，與驗收「既有測試全數通過」字面衝突 | 🟢 | PR 3 已解決，而且**不用改寫測試**（見處理紀錄） |
| S0A-006 | PR 5 的 `key_points` 改成物件後，現有前端（`MeetingResult.tsx:276`）會因直接渲染物件而出錯 | 🟢 | 前端 S0-B PR 1 起接受兩種形狀；後端 PR 5b 改為物件並在讀取時轉接舊資料（見處理紀錄） |
| S0A-007 | `db.list_meetings(owner_id=…)` 的篩選分支用到 PR 3 才建立的 `meetings.owner_id` 欄位，目前沒有測試 | 🟢 | PR 3 已補測試 |
| S0A-008 | 路由以 `from ..deps import scope` 匯入，測試 monkeypatch `deps.scope` 不影響列表端點 | 🟢 | 交給 M17 參考：測試時改 patch 使用處，或路由改為 `deps.scope()` 呼叫 |
| S0A-009 | K1 規定 `template` 在建立與 PATCH 時要對照模板登記表驗證，目前只有欄位，API 還不能設定 | 🟢 | PR 5a 已解決（見處理紀錄） |
| S0A-010 | `add_meeting_view` 拿到完整會議 dict，理論上能改既有欄位（規格書要求唯讀） | 🟢 | 評估改傳複本的成本（每次 GET 要複製整份逐字稿）；或加測試只允許新增欄位 |
| S0A-011 | Docker 驗證每次都重新 `apt-get`／`pip`，網路慢時要 8 分鐘以上 | 🟢 | 做一個預裝 ffmpeg 與相依套件的測試映像（或等 S0-B 的 CI 就緒後交給 CI） |
| S0A-012 | Docker Desktop 沒有正常關閉時會留下 socket 檔，下次啟動卡在錯誤視窗（[PR1 E4](PR1-routes-split.md)）；2026-11-20 下午又發生一次 | 🔴 | 每次照 E4 處理（Quit → 從 WSL 刪除 → 重啟）；根本原因在 Docker Desktop，本專案無法修，只能記錄。收工前請用 Docker Desktop 的 Quit 正常關閉 |
| S0A-013 | 疊加 PR 合併順序：PR #1 合併後，PR #2 的 base 沒有先改成 `main`，結果 PR #2 被合進 `a/s0-routes-split`，`main` 沒有拿到 | 🟢 | 已用本機 merge 補進 `main`（見處理紀錄）；之後的 PR 一律直接以 `main` 為 base |
| S0A-014 | `FAKE_LLM` 開啟時 `llm_configured` 為 `false`，現有前端會顯示「未設定金鑰」提示 | 🟢 | S0-B：前端讀 `/api/health` 的 `fake_llm`，為真時改顯示「示範用固定內容」（PR5a CR-1） |

## 處理紀錄

### 2026-11-20
- 建立本清單（PR 1 期間發現 S0A-001～004；讀程式碼時發現 S0A-005、006）。
- **S0A-001 → 🟢**：不在本機裝 ffmpeg，改在 `python:3.11-slim` 容器內安裝 ffmpeg 跑全部測試。本分支 82 passed／1 failed，`main` 72 passed／1 failed，唯一失敗兩邊相同（BL-001）；原本跑不了的 21 個全部通過。過程中 Docker Desktop 因殘留 socket 檔無法啟動，處理方式見 [PR1-routes-split.md E4](PR1-routes-split.md)。之後的 PR 都用同樣方式驗證。
- **S0A-002 → 🟢（PR 2）**：`_require`、`_require_idle` 移到 `deps.require_meeting()`；`_shared.py` 只留欄位驗證，並改成公開名稱 `check_title`、`check_date`、`check_participants`。
- PR 2 code review 新增 S0A-007、S0A-008。
- **S0A-005 → 🟢（PR 3）**：legacy SQL 搬到 `migrations/legacy_00N_*.py`，但 `db.MIGRATIONS` 仍指向它們的 `up()`，legacy 執行器 `migrate()` 留在 `db/__init__.py`；所以既有測試替換 `db.MIGRATIONS` 仍然有效，**一行都不用改**。
- **S0A-007 → 🟢（PR 3）**：`owner_id` 欄位建立後，新增 `test_list_meetings_filters_by_owner`、`test_require_meeting_with_matching_owner`。
- PR 3 code review 新增 S0A-009。
- **S0A-004 → 🟢（PR 4）**：外掛（`plugins/`）匯入失敗只記錄日誌並略過，符合規格書 §3.1「選做模組移除後系統仍可運作」與 K2「不得拖垮主流程」；路由（`routes/`）匯入失敗則讓服務不啟動。基線登記放在 `baseline.py` 由 `create_app()` 一定會執行，不受外掛失敗影響。由 `test_broken_plugin_is_skipped` 驗證。
- PR 4 code review 新增 S0A-010。
- **分工變更**：hhyn07 負責 S0 全部（含 S0-B），S0 的 PR 自行審核合併；另一位同學等 S0 完成後才做 M01～M06。S0A-006、S0A-009 不再需要和 B 協調，預計處理已改寫。
- **合併 S0 進 `main`**：hhyn07 在 GitHub 合併了 PR #1；PR #2 因為 base 是 `a/s0-routes-split`，被合進那個分支而沒有進 `main`（S0A-013）。改在獨立的 git worktree 以 `--no-ff` 依序合併 `a/s0-db-deps`、`a/bl-001-transcript-size`、`a/s0-migrations`、`a/s0-hooks`，無衝突；合併後的檔案與 `a/s0-hooks` 完全相同（`git diff` 為空），Docker 完整測試 **174 passed**，再快轉推到 `origin/main`（`e15d977..2ddca44`）。M01、M05 的分支沒有合併。BL-001、PR 3、PR 4 因此沒有 GitHub PR 紀錄。
- 啟動 Docker 時再次遇到殘留 socket（S0A-012），照 E4 處理後正常。
- **S0A-009 → 🟢（PR 5a）**：建立會議（表單欄位 `template`，沒填＝`general`）與 `PATCH /meetings/{id}`（`template`）都以 `check_template()` 對照 `hooks.register_template` 的登記表驗證，未登記或空白回 422；`MeetingOut` 回傳 `template`。
- **S0A-006 → 🟡（S0-B PR 1）**：前端 `Summary.key_points` 型別改為「字串或物件」，結果頁兩種都能顯示；型別檢查在改型別時就抓到了舊寫法會壞的地方。等 PR 5b 合併後再確認。
- **S0A-006 → 🟢（PR 5b）**：後端改存物件、讀取時把舊的字串轉成物件（`db.text_items`），API 一律回傳物件；前端在 S0-B PR 1 已能顯示兩種形狀，所以合併順序不再有空窗。
- **S0A-014 → 🟢（S0-B PR 2）**：前端讀 `fake_llm`，顯示開發模式提示、不顯示「未設定金鑰」。
- **S0A-011 → 🟢（S0-B PR 4）**：完整的後端測試改由 GitHub Actions 跑（有 pip 快取）；本機仍可用原本的 Docker 指令。
- **S0 獨立審查（PR 6）**：中 4、低 8，全部處理（第 12 項效能是推測，移交 S0B-008 由 M03 實測）。細節見 [PR6-review-fixes.md](PR6-review-fixes.md)。
- **S0A-003 → 🟢（PR 6）**：新增測試，`/api/meetings/` 下不得有單層固定路徑。
- **S0A-008 → 🟢（PR 6）**：列表端點改呼叫 `deps.scope()`，有測試。
- **S0A-010 → 🟢（PR 6）**：meeting_view 改寫或刪除既有欄位會被還原並略過（淺層比對；就地修改既有串列偵測不到）。
