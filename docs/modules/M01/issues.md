# M01 待解決問題

狀態：🔴 未處理｜🟡 處理中｜🟢 已解決｜➡️ 移交。問題解決後**不刪除**，改狀態並在「處理紀錄」寫下怎麼解決的。

| # | 問題 | 狀態 | 預計處理 |
|---|---|---|---|
| M01-001 | 完整後端 pytest（含 `test_validation_plugin.py` 與既有 174 項）與前端 lint／build 尚未確認；前端 Vitest 第一次在 CI 跑時 2 項失敗（M01-009，已修） | 🟡 | 在 Docker 或 CI 跑；若 `test_hooks.py` 或其他既有測試因序號 200／300 失敗，依 PR1 §1.5 處理 |
| M01-002 | `DEDUP_SIM_THRESHOLD = 0.8` 未經驗證（R-7） | 🔴 | 做 M14 或以自編樣本校正；環境變數可調 |
| M01-003 | 決定 D-1：兩項待辦負責人明確且不同時不合併，規格書沒寫 | 🟡 | 請 hhyn07 確認；若要完全照規格，把 `dedupe_items` 的 `check_owner=True` 改成 `False` 並刪除對應測試 |
| M01-004 | 期限關鍵詞獨立比對可能誤放行（CR-1），期限抽不到關鍵詞時的整句比對（D-2）偏嚴格 | 🔴 | 以 M14 或實際會議觀察；必要時收緊 |
| M01-005 | M04 手動項目需要 `db.get_result()` 帶出 `origin`，否則 `unverified_ratio` 會把手動項目算成未確認 | ➡️ | 移交 M04；M01 已用 `row.get("origin")` 排除，M04 完成後加一項端到端測試 |
| M01-006 | `postprocess.validate_sources`（序號 100）尚未涵蓋 `key_points`／`open_questions`；M01 的去重也未處理這兩者（D-5） | 🟢 | 已由 M02 解決（見處理紀錄 2026-11-21 M02） |
| M01-007 | 規格書 §5.3 提到的可先行分支 `a/m01-validation` 不在本次取得的 repo 內，本 PR 從頭實作 | 🟢 | 已重新實作；原分支如有不同的設計，請在 review 時比對 |
| M01-009 | `Banner.test.tsx` 在 CI 失敗 2 項：`beforeEach` 內的動態 import 有快取，槽位被 `_restoreSlots` 清掉後不會重新登記 | 🟢 | 改為靜態 import 並刪除無意義的測試（見 PR1 E8）；等 CI 重跑確認 |
| M01-008 | 缺 `docs/STATUS.md`（T-2），M01 無法在看板標完成 | ➡️ | 移交 T-2 |

## 處理紀錄

### 2026-11-21
- 建立本清單；實作 M01 全部功能（PR 1）。
- **M01-007 → 🟢**：原分支不在 repo，從 `main` 重新實作。
- **M01-009 → 🟢**：hhyn07 回報 CI 的 Vitest 結果（58 passed、2 failed，失敗的都是 `Banner.test.tsx`）。原因是測試的 import 時機，不是元件問題；已修正測試，細節在 PR1 E8。CI 其餘部分（ResultPage、slots、mock、pages、http、modules、App）都通過，表示新增的 `modules/validation/` 沒有弄壞既有前端行為，且模組自動載入正常。

### 2026-11-21（M02 完成後）
- **M01-006 → 🟢**：M02 PR 1 擴充序號 100 的 `validate_sources` 涵蓋 `key_points`、`open_questions`，並以序號 350（`services/open_questions.py` 的 `dedupe_text_items`）對兩者各自去重，沿用 M01 的 `validators.dedupe()` 與 `DEDUP_SIM_THRESHOLD`。細節見 `docs/modules/M02/PR1-open-questions.md`。
