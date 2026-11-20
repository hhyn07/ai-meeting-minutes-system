# S0-A PR 3：命名遷移＋K1 共用欄位

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0-migrations`（疊在 `a/bl-001-transcript-size` 上） |
| 性質 | 新增遷移機制與共用欄位；API 不變 |
| 動到共用檔 | **是**：`migrations/*s0_shared*`（原規格書 §8.3 需 B 審核；2026-11-20 起改由 hhyn07 自行審核合併） |

## 1. 做了什麼

### 1.1 新增 `app/migrations/`

| 檔案 | 內容 |
|---|---|
| `__init__.py` | 遷移規則說明（兩種遷移、只能動自己的表、S0 永遠第一、日期不得早於 20261116、合併後不可改） |
| `legacy_001_p0_baseline.py` | v0.3 的遷移 1，SQL 從舊 `db.py` **原樣搬來**（AST 比對相同） |
| `legacy_002_transcript_first.py` | v0.3 的遷移 2，同上 |
| `20261116_000_s0_shared_columns.py` | **K1 共用欄位**：meetings 5 欄、transcript_segments 2 欄、summaries 3 欄、action_items 4 欄、decisions 3 欄，加上 `owner_id`、`series_id` 兩個索引 |

### 1.2 遷移執行流程（`db.init_db()`）

1. **legacy**：`db.migrate()` 照舊用 `PRAGMA user_version` 執行 `db.MIGRATIONS`（1、2）。`user_version ≥ 2` 的 v0.3 資料庫會直接跳過。
2. **命名遷移**：`db.core.apply_named_migrations()`
   - 建立 `schema_migrations(name, applied_at)`
   - 依**檔名排序**找出 `app/migrations/` 裡尚未記錄的遷移（略過 `legacy_` 與底線開頭的檔案）
   - **每個遷移一個獨立交易**，成功後寫入紀錄；失敗就整步回滾並往上拋 → 服務不啟動

### 1.3 S0A-005 不用改寫測試了

原本以為改成命名遷移後，`test_core.py` 那兩支直接替換 `db.MIGRATIONS` 的測試一定要改寫。實際做法是：legacy SQL 搬到 `migrations/legacy_00N_*.py`，但 `db.MIGRATIONS` 仍然指向這兩個檔的 `up()`，legacy 執行器 `migrate()` 也留在 `db/__init__.py`。這樣既有測試**一行都不用改就全部通過**。

## 2. 個別功能檢測

新增 `tests/test_migrations.py`（10 項）：

| 測試 | 檢測內容 | 對應 |
|---|---|---|
| `test_fresh_database_has_all_k1_columns` | 新資料庫：K1 的 17 個欄位全部存在，**型別、NOT NULL、預設值**都與規格書一致；`user_version`＝2；`schema_migrations` 只有 S0 那一筆 | K1 |
| `test_contract_migrations_upgrade_v03_keeps_data_and_fills_defaults` | 從 v0.3 資料庫（`user_version`＝2，含會議、逐字稿、摘要、待辦、決議）升級：資料都在，舊資料列的新欄位帶入預設值（`template`＝general、`origin`＝ai、`open_questions`＝[] 等） | §5.1 驗收 3、§10.2 `test_contract_migrations` |
| `test_contract_migrations_rerun_does_not_reapply` | 連續啟動兩次不重跑（重跑 `ALTER TABLE` 會因欄位已存在而失敗） | §5.1 驗收 3 |
| `test_failed_named_migration_rolls_back_and_is_not_recorded` | 失敗的遷移：已執行的部分回滾、不記錄；前一個成功的遷移保留（證明是獨立交易） | §5.1 驗收 3 |
| `test_failed_named_migration_aborts_startup` | 遷移失敗時 `init_db()` 拋出例外，服務不啟動 | §3.2 |
| `test_runner_applies_in_list_order_and_records_each` | 執行器依序執行、每個都記錄、已記錄的不再執行 | §3.2 |
| `test_discovery_sorted_s0_first_and_skips_legacy` | 自動找到的遷移依檔名排序、**S0 永遠第一個**、日期都不早於 20261116、不含 legacy | §3.2 |
| `test_legacy_migrations_still_patchable_via_db_MIGRATIONS` | `db.MIGRATIONS` 指向 legacy 檔案的 `up()` | S0A-005 |
| `test_list_meetings_filters_by_owner` | `db.list_meetings(owner_id=1)` 只回傳擁有者 1 的會議 | **S0A-007** |
| `test_require_meeting_with_matching_owner` | 範圍受限時：自己的會議取得得到；別人的、沒有擁有者的都是 404 | K3、S0A-007 |

**其他檢查**

| 檢查 | 結果 |
|---|---|
| legacy SQL 與 v0.3 原檔逐字相同（AST） | ✅ 兩個都相同 |
| 既有遷移測試（`test_migrates_p0_database_keeping_data`、`test_failed_migration_rolls_back`）不修改就通過 | ✅ |
| OpenAPI 與 v0.3 逐位元組相同（新欄位不會出現在 API 回應，因為回應模型沒有設定 `extra`） | ✅ |
| 本機（無 ffmpeg） | 129 passed、21 failed（21 個都是缺 ffmpeg） |
| **Docker（python:3.11-slim＋ffmpeg）** | **150 passed、0 failed** |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 自己檢查時發現測試 `test_migrations_run_in_filename_order` 名不副實：它實際驗證的是「照呼叫端給的順序」，不是檔名順序 | 寫測試時把執行器和自動尋找的責任混在一起 | 改名為 `test_runner_applies_in_list_order_and_records_each`，並加上「不重跑」的檢查；排序交給 `test_discovery_sorted_s0_first_and_skips_legacy` 驗證 | ✅ 已解決 |
| E2 | 自己檢查時發現 `pytest.raises(Exception)` 範圍太寬，任何錯誤都會讓測試通過 | — | 改為明確檢查 `AppError` 而且狀態碼是 404，並多測「沒有擁有者」的會議 | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 確認 | `SELECT *` 會把新欄位帶進會議 dict（`template`、`is_demo` 等） | API 回應模型會過濾掉，OpenAPI 與回應不變；匯出與管線只讀特定欄位，不受影響。全部測試通過 |
| CR-2 | 注意 | K1 規定 `template` 在建立與 PATCH 時要「對照模板登記表驗證」，本 PR 只建了欄位 | 模板登記表是 PR 4 的 `register_template`；驗證時會在 API 新增 `template` 欄位，OpenAPI 會變 → [S0A-009](issues.md) |
| CR-3 | 注意 | K1 規定 `summaries.generated_at` 由基線在首次生成時寫入，本 PR 只建了欄位 | 規劃在 PR 5（`save_summary` 補寫 `generated_at`），已列在 S0-A README |
| CR-4 | 確認 | `schema_migrations` 在交易外以 `CREATE TABLE IF NOT EXISTS` 建立 | 這個語句本身是冪等的，重複執行不會有影響 |
| CR-5 | 確認 | SQLite 的 `ALTER TABLE ADD COLUMN` 可以在交易內回滾 | 由 `test_failed_named_migration_rolls_back_and_is_not_recorded` 實測證明 |
| CR-6 | 確認 | 「日期不得早於 20261116」原本只是文件裡的約定，容易被忽略 | 已寫成測試，違反時 CI 會失敗 |
| CR-7 | 小 | legacy 遷移不寫入 `schema_migrations`（仍只看 `user_version`） | 刻意如此，兩種遷移的紀錄來源各自清楚；`migrations/__init__.py` 已說明 |
