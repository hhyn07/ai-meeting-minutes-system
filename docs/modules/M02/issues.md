# M02 待解決問題

狀態：🔴 未處理｜🟡 處理中｜🟢 已解決｜➡️ 移交。問題解決後**不刪除**，改狀態並在「處理紀錄」寫下怎麼解決的。

| # | 問題 | 狀態 | 預計處理 |
|---|---|---|---|
| M02-001 | 完整後端 pytest（含 `test_open_questions_api.py` 與所有需要 FastAPI 的既有測試）、前端 Vitest／tsc／ESLint／build／零修改驗收**尚未在真實環境執行**（開發環境沒有網路與這些套件）；後端新測試只在 pydantic／pytest 替身下跑過 63 項、M01 的 86 項迴歸通過 | 🟡 | 在 Docker 或 CI 跑 PR1 §4.3 的指令；若 `test_hooks.py`、`test_core.py` 有其他因 schema／提示詞變更而失敗的斷言，比照 E1、E2 處理 |
| M02-002 | 真實 Gemini 尚未驗證：(a) 含 `open_questions` 的 response schema 是否被 SDK／API 接受（已用 `default_factory` 避開 `default`）；(b) 模型是否真的填對 `source_idx`；(c) 輸出變長後被 `MAX_TOKENS` 截斷的機率 | 🔴 | T-1：`python scripts/check_gemini.py <短音檔>`（已加印重點／待確認事項的數量與來源無效數）；若 (a) 失敗，改成手寫 response schema |
| M02-003 | 提示詞品質未驗證：模型可能過度產生待確認事項、或把已是待辦／決議的內容又放進待確認事項（不跨清單去重）；去重門檻 0.8 未經校正（R-7） | 🔴 | 以 M14 或實際會議觀察；必要時收緊提示詞或加跨清單比對 |
| M02-004 | 待確認事項超過 5 項時保留「模型給的前 5 項」，不是依重要性 | 🔴 | 規格如此；若實際會議常超過 5 項再評估（例如要求模型依重要性排序） |
| M02-005 | LLM 文字若含 Markdown 連結語法（`[x](http://…)`）會原樣出現在匯出的 Markdown（重點同樣，基線行為）；網頁端是純文字不受影響 | 🔴 | 低風險；若匯出會被別的系統渲染，再統一跳脫（需動基線 `export.py`） |
| M02-006 | 重新生成（M05）呼叫 `save_summary` 時要帶 `open_questions`，否則會被清成 `[]`；M04 的 `PATCH /summary` 也要處理這個形狀 | ➡️ | 移交 M05、M04；M05 完成後加一項端到端測試 |
| M02-007 | `test_contract_demo_fixture`（M06）尚不存在；前端共用 fixtures 沒有 `open_questions`（依 S0-B 規則只在模組 `mock.ts` 擴充） | ➡️ | 移交 M06：示範資料要涵蓋 `summary.open_questions`（`fake_meeting.json` 與 `mock.ts` 已有可參考的內容） |
| M02-008 | `hooks.RESERVED_POSTPROCESS_ORDERS`（說明用字典）與 K2 保留序號表沒有列出 M02 使用的 350 | ➡️ | 移交 S0 負責人（hhyn07）：契約變更流程補登記；不影響功能（`add_postprocessor` 只檢查序號衝突） |
| M02-009 | 為了配合 schema 與提示詞變更，修改了兩個既有測試（`test_core.py` 一行、`test_hooks.py` 一個測試的開頭） | 🟢 | 已修改並說明（PR1 §3 E1、E2）；等 CI 確認其餘斷言 |
| M02-010 | 原本在 hhyn07 本機分支 `a/m02-schema`（未 commit）的 M02 PR 1 不在本次取得的 repo 內 | 🟢 | 已從目前的程式重新實作；原分支如有不同設計，請在 review 時比對 |
| M02-011 | 缺 `docs/STATUS.md`（T-2），M02 無法在看板標完成 | ➡️ | 移交 T-2（沿用 M01-008） |

## 處理紀錄

### 2026-11-21
- 建立本清單；實作 M02 全部功能（PR 1）。
- **M02-009 → 🟢**、**M02-010 → 🟢**：見上表。
- **M01-006 → 🟢**（M01 的清單）：序號 100 已涵蓋 `key_points`／`open_questions`；兩者的去重由 M02 的序號 350 處理。
