# S0-A 後端接縫與共用欄位

| 負責 | 等級 | 估算 | 規格 |
|---|---|---|---|
| hhyn07（2026-11-20 起負責 S0 全部：S0-A＋S0-B） | 必做 | 3 人天 | 規格書 v1.1 §3.2、§3.4（K1–K10）、§5.1 |

**目標：** 讓之後的後端模組只靠「新增檔案」就能加功能，兩人不在同一個大檔上衝突。

## PR 拆分與進度

| PR | 內容 | 狀態 | 文件 |
|---|---|---|---|
| 1 | 拆路由：`routes/meetings.py` → 6 個模組；`main.py` 自動掛載 | ✅ 完成，已開 [PR #1](https://github.com/hhyn07/ai-meeting-minutes-system/pull/1)，待合併（2026-11-20 起由 hhyn07 自行審核合併） | [PR1-routes-split.md](PR1-routes-split.md) |
| 2 | 拆資料層 `db.py` → `db/`；`deps.py`（`require_meeting`、`scope`）＋ K3 契約測試 | ✅ 完成，已開 [PR #2](https://github.com/hhyn07/ai-meeting-minutes-system/pull/2)（base＝PR 1 的分支；PR #1 合併後改 base 為 `main`），待合併（2026-11-20 起由 hhyn07 自行審核合併） | [PR2-db-deps.md](PR2-db-deps.md) |
| 3 | 命名遷移 `schema_migrations` ＋ K1 共用欄位遷移 | ✅ 完成（疊在 BL-001 上） | [PR3-migrations.md](PR3-migrations.md) |
| 4 | 擴充點 `hooks.py`、`plugins/`、`prompt.py`、`postprocess.py`、`exporters/`、`export_model.py`、`similarity.py` | ✅ 完成（疊在 PR 3 上） | [PR4-hooks.md](PR4-hooks.md) |
| 5 | `key_points` 物件形狀（K6）、`generated_at`、`FAKE_LLM` | 🔲（會讓現有前端壞掉；S0-B 也由 hhyn07 負責，自行安排與前端的合併順序，見 [S0A-006](issues.md)） | — |

## 驗收條件（§5.1）進度

- [x] OpenAPI 路徑與方法集合與改動前相同（快照測試，PR 1）
- [x] 既有 62 個測試全數通過——BL-001 修正（疊在 PR 2 上）後，Docker 140 項全部通過
- [x] 零修改擴充測試（PR 4，`test_zero_modification_extension`：新增 route＋plugin＋migration 後三者生效，`app/` 既有檔案 SHA-256 不變）
- [x] v0.3 資料庫升級、不重跑、失敗回滾（PR 3，`test_migrations.py`）
- [ ] 舊字串 `key_points` 轉成物件（PR 5）
- [ ] `FAKE_LLM=true` 無金鑰走完到 `done`（PR 5）
- [x] K3 契約測試：`routes/`、`plugins/` 不直接呼叫 `db.get_meeting(`（PR 2，`test_contract_access`）

待解決問題見 [issues.md](issues.md)。
