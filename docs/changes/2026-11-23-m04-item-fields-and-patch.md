# 契約變更：M04 對外提供 K1 欄位、擴充 PATCH action-items

日期：2026-11-23　提出：M04　依據：規格書 v1.1 §5.6、§8.3（動到共用檔，對方必審）

## 為什麼必須動共用檔

M04 規格要求「擴充既有端點 `PATCH /api/meetings/{id}/action-items/{item_id}`（原本只有 `is_done`）」，並讓畫面顯示鎖頭、「新」、「手動新增」。這兩件事用「只新增檔案」做不到：

1. **同一個「方法＋路徑」不能由兩個路由模組各註冊一次。** `main.include_route_modules()` 依檔名排序掛載，`routes/items.py` 先於 `routes/items_edit.py`，先掛載的會吞掉後者，M04 的擴充永遠不會被執行。而 `test_routes_split.test_each_route_module_owns_its_endpoints` 規定 `items` 路由模組恰好只擁有這一條 PATCH。所以擴充必須發生在 `routes/items.py` 內。
2. **K1 欄位（`edited_by_user`、`is_new`、`origin`、`due_date`）已在資料庫，但 API 沒有對外提供。** K1 表把 `is_new` 的讀取者標為「UI」，S0-A 漏了這一步。`MeetingOut` 只在頂層 `extra="allow"`，巢狀的 `ActionItemOut` 會丟掉未宣告欄位，所以不能用 `add_meeting_view` 補。

## 變更內容（全部向下相容、只加法或等價替換）

| 檔案 | 變更 | 相容性 |
|---|---|---|
| `backend/app/schemas.py` | `ActionItemOut` 加 `due_date`、`edited_by_user`、`is_new`、`origin`；`DecisionOut` 加 `edited_by_user`、`is_new`、`origin`；`SummaryOut` 加 `edited_by_user`（全部有預設值）。移除不再使用的 `ActionItemPatch`（唯一使用者是 `routes/items.py`） | 回應只多欄位；沒有任何欄位改名、移除或改型別 |
| `backend/app/db/summary.py` | `get_result` 多讀上述欄位；新增 `ACTION_COLS`／`DECISION_COLS` 與 `action_row()`／`decision_row()`，讓 `get_result` 與 `db/editing.py` 共用同一份列轉換 | 原有鍵、型別、`source_sec` 的 `-1 → None` 轉換不變 |
| `backend/app/routes/items.py` | `PATCH …/action-items/{item_id}` 改由 `routes/_edit.py` 處理，body 由 `services/edit_rules.py` 驗證 | `{"is_done": true}` 的請求、回應、404、409 行為不變。**收緊**：`is_done` 必須是布林（原本 pydantic 會把 `1`、`"yes"` 當成 true）；空 body 與未知欄位回 422 |
| `backend/tests/test_open_questions_api.py`（M02 的測試） | `test_response_shape_has_objects_for_key_points_and_open_questions` 的 `set(m["summary"])` 斷言加入 `edited_by_user`，並檢查它預設為 `False` | 這條斷言守的是 K6 的物件形狀，原本要求 `summary` 的鍵**恰好**三個；M04 刻意加了第四個，所以斷言必須同步。其餘斷言（`open_questions`、`key_points` 的內容與形狀）不變 |

**這是整個變更中唯一修改既有測試的地方，也是我在沙箱裡「用搜尋才發現」的：既有後端測試套件（需 pydantic／FastAPI）無法在沙箱執行，是靠逐一搜尋整份 tests/ 的整份相等與鍵集合斷言找到的。** 搜尋範圍與結果見 [PR1 文件](../modules/M04/PR1-editing.md)「風險」。

沒有動：`db/__init__.py`、`main.py`、`deps.py`、`errors.py`、上表以外的既有測試檔、`api/types.ts`、任何前端共用檔（前端以 TypeScript 介面合併擴充）。

## 驗證

- `test_contract_openapi_snapshot`：快照內的路徑＋方法全部仍在（M04 只新增）。
- `test_routes_split`：`items` 仍恰好擁有該條 PATCH；沒有任何「方法＋路徑」重複。已用替身載入確認；真實 FastAPI 下請以 CI 為準。
- `tests/test_edit.py::test_baseline_is_done_patch_still_works`：基線行為不變。
- `tests/test_edit_store.py::test_legacy_rows_without_flags_read_as_ai_unlocked`：遷移前的舊資料讀出為 `origin='ai'`、未鎖定。

## 對其他模組的影響

- **M05**：讀 DB 的 K4 欄位不受影響。可直接依賴 API 回傳的 `is_new`、`origin`。
- **M13a／M13b**：`due_date` 現在可由 PATCH 寫入、由 GET 讀出；日期選擇器請掛在 `result.item.extraFields`，寫入走 `PATCH`。
- **M10、M18**：回應多了欄位，不影響既有解析。
