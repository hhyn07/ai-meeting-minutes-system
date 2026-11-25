# 契約變更：M05 修正 R-1／O-4，並加入重新生成所需的接縫

日期：2026-11-24　提出：M05　依據：規格書 v1.1 §5.7「必須一併修正的既有行為」、§8.3（動到共用檔，對方必審）

## 為什麼必須動既有檔案

規格 §5.7 明定 M05 **必須**修正三個既有行為（O-3／R-1 兩處、O-4），它們都在既有檔案裡，不可能「只新增檔案」。

## 變更內容

| 檔案 | 變更 | 相容性 |
|---|---|---|
| `backend/app/db/meetings.py` | `repair_interrupted()`：**有摘要列的 `summarizing`**（＝重新生成被中斷）改回 `done`＋`error_message`，不改 `failed`；其餘行為不變。兩步在同一交易內。回傳值由「標記為 failed 的數量」改為「修復的總數」 | 沒有摘要列時行為完全相同；既有測試（回傳 3）仍通過 |
| `backend/app/services/pipeline.py` | ① `prepare_retry()`：已有摘要列時不 `clear_summary()`。② `run_meeting()`：不需轉寫、要摘要、且**已有摘要列**時，改走 `regenerate.run_regeneration()`（合併），不走第一次生成 | 沒有摘要列時與原本相同（`test_summary_failure_keeps_transcript_and_retry_skips_stt` 等路徑不變） |
| `backend/app/routes/meetings_core.py` | `GET /meetings/{id}`：`done`，**或 `summarizing` 且有摘要列**時回傳摘要、待辦、決議 | 沒有摘要列的 `summarizing`（第一次生成）仍只回傳逐字稿 |
| `backend/app/config.py` | 新增 `MERGE_SIM_THRESHOLD`（環境變數，預設 0.6，非法值退回預設）與 `_unit_float` | 只加 |
| `backend/app/main.py` | 啟動時修復的日誌訊息（原文「標記為 failed」，現在可能是回到 done） | 只改訊息 |
| `.env.example` | 新增 `MERGE_SIM_THRESHOLD` 說明（註解掉的範例） | 只加 |
| `frontend/src/result/SummaryTab.tsx` | `summarizing` 且已有摘要時顯示既有內容（編輯元件只在 `done` 覆蓋，所以這裡是唯讀版）| `done` 與其他狀態行為不變 |
| `frontend/src/result/ResultPage.tsx` | 預設分頁與分頁徽章：重新生成中視同有結果 | 其他狀態不變 |
| `frontend/src/mock/baseline.ts` | 新增 Mock 專用匯出 `liveMockMeeting()` | 只加；不影響正式建置的行為 |

**沒有動：** `db/__init__.py`、`deps.py`、`errors.py`、`hooks.py`、`schemas.py`、`api/types.ts`、`slots.ts`、`modules.ts`、任何既有測試檔。回應只多欄位（`summary_stale`、`generated_at`），沒有欄位改名、移除或改型別；OpenAPI 快照只新增路徑。

## 驗證

- `test_regenerate.py`：`prepare_retry` 保留既有摘要；舊版 `failed`＋摘要列按重試後走合併（成功與失敗兩種）；`repair_interrupted` 兩種情況（有／沒有摘要列）；GET 在兩種 `summarizing` 的差異。**還原成舊行為時這些測試會變紅**（變異驗證）。
- 既有測試回歸比對（能在本機執行的檔案）：原始碼與修改後結果完全相同。
- 真實 FastAPI 下的 `test_contract_openapi_snapshot`、`test_routes_split`、`test_contract_access` 請以 CI 為準（`test_contract_access` 的靜態掃描已在本機通過）。

## 對其他模組的影響

- **M04**：重新生成期間（`summarizing`）M04 的寫入端點回 409（原本就依狀態守門）。M04 的 I-1（沒有墓碑）由 M05 決定接受，見 M05 `issues.md` I-1。
- **M08**：寫入 `meetings.transcript_edited_at` 即可啟用「摘要可能過時」。
- **M06**：示範資料可加入 `summary_stale: true` 與含 `[重新產生失敗]` 的會議以示範橫幅。
