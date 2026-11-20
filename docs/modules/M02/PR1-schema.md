# M02 PR 1：LLM 輸出 schema v2 與提示詞（可先行部分）

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/m02-schema`（疊在 M05 `a/m05-merge` 上） |
| 新增檔案 | `services/llm_schema_v2.py`、`tests/test_open_questions.py` |
| 動到共用檔 | 否 |

## 1. 做了什麼

| 內容 | 說明 |
|---|---|
| `TextItem` | 重點／待確認事項：`text`（不可空白）、`source_idx`（容錯規則與 v1 相同：非負整數，其他一律視為沒有來源） |
| `LLMOutputV2` | `key_points` 1～7 個物件；`open_questions` 0～5 個，**超過 5 個保留前 5 個、不算格式錯誤**；`action_items`、`decisions` 沿用 v1 |
| 字串容錯 | 模型偶爾仍回傳字串陣列時，轉成 `{text, source_idx: None}`，不讓整份輸出因此失敗 |
| `PROMPT_RULES_V2` | 要附加到提示詞的規則：重點附來源、無法判斷的事項放進待確認事項 |
| `resolve_text_sources()` | 重點與待確認事項的來源回填（K5）：`source_idx` 必須存在；`source_sec` 一律取該句 `start_sec`；沒有時間戳記的會議為 0.0（與既有的 `llm.resolve_sources` 相同） |

### 為什麼還沒接上管線

要把 `key_points` 改成物件存進資料庫，需要 S0-A PR 5（K6 形狀變更）。而 PR 5 會讓目前的前端壞掉（S0A-006），必須先和 B 約好合併時機。所以這個 PR 只做規格書標為「可先行」的部分：schema、提示詞、單元測試。現在的摘要流程**完全不受影響**，仍然使用 v1 的 `LLMOutput`。

## 2. 個別功能檢測

`tests/test_open_questions.py`（18 項）：

| 測試 | 內容 | 對應驗收 |
|---|---|---|
| `test_valid_output_with_sources` | 帶來源的重點與待確認事項可以正確解析 | — |
| `test_open_questions_default_empty` | 沒給待確認事項時為空陣列 | — |
| `test_acceptance_3_eight_open_questions_truncated_to_five_not_error` | 8 項 → 保留前 5 項，不報錯 | 3 |
| `test_acceptance_2_short_meeting_one_key_point_ok` | 只有 1 個重點也可以 | 2 |
| `test_key_points_count_limits` ×4 | 0 個 → 錯誤；1、7 個 → 可以；8 個 → 錯誤 | — |
| `test_legacy_string_key_points_coerced` | 字串陣列自動轉成物件 | — |
| `test_source_idx_cleaned_like_v1` ×6 | 3、"2" → 有效；-1、"x"、True、None → 沒有來源 | — |
| `test_blank_text_rejected` | 空白文字報錯 | — |
| `test_acceptance_1_resolve_sources_uses_segment_start_sec` | 存在的句編號 → `source_sec`＝該句 `start_sec`；不存在或沒有 → 來源未確認；沒有時間戳記 → 0.0 | 1 |
| `test_prompt_rules_mention_both_fields` | 提示詞規則有提到兩個欄位 | — |

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 自己檢查時發現測試 `test_v1_pipeline_untouched` 是靠檢查函式內部用到的名稱（`__code__.co_names`）來判斷，非常脆弱，而且沒有真的驗到「管線沒變」 | 想證明一件「沒有發生」的事，卻選錯了方法 | 刪掉這個測試。「管線沒變」改由完整測試套件全部通過來證明，並寫在本文件 §1 | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 確認 | 重複使用了 `schemas._clean_idx`（底線開頭的內部函式） | 刻意的，讓兩版的來源容錯規則一致；PR 2 接上管線時可以考慮改成公開名稱 |
| CR-2 | 注意 | `resolve_text_sources` 和 `llm.resolve_sources` 的邏輯重複 | PR 2 接上管線時，合併成同一個函式 → [M02-002](issues.md) |
| CR-3 | 注意 | 待確認事項超過 5 項時，直接丟掉第 6 項以後的內容，沒有任何紀錄 | 照規格書規定；之後可以考慮在日誌記下被截掉的數量（不含內容） |
| CR-4 | 確認 | v2 還沒接上管線，現有行為不變 | 完整測試套件通過（見下方 Docker 結果） |
