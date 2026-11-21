# M02 待確認事項與重點來源

| 負責 | 等級 | 估算 | 規格 |
|---|---|---|---|
| 另一位同學（2026-11-20 起負責 M01～M06） | 必做 | 2 人天 | 規格書 v1.1 §5.4、K1（`summaries.open_questions`）、K5、K6、K9 |

**目標：** LLM 摘要新增「待確認事項」（逐字稿無法判斷、需與會者之後確認的事項，不硬歸類為待辦或決議）；
重點與待確認事項都附逐字稿來源（可跳轉）；結果頁新增區塊、Markdown 匯出新增區塊。

## PR 拆分與進度

| PR | 內容 | 狀態 | 文件 |
|---|---|---|---|
| 1 | 全部：LLM schema v2、提示詞規則、來源回填、去重、儲存與讀取、匯出、前端 `modules/open-questions/`、後端與前端測試 | 🟡 已完成，待在 Docker／CI 跑完整測試後合併（見 [issues.md](issues.md) M02-001） | [PR1-open-questions.md](PR1-open-questions.md) |

> `docs/README.md` 提到 M02 的 PR 1 原本在 hhyn07 本機分支 `a/m02-schema`、檔案未 commit，不在本次取得的 repo 內，
> 所以本 PR 從目前的 `main`＋M01 重新實作，沒有沿用該分支（M02-010）。

## 驗收條件（§5.4）進度

- [x] 1. 範例會議中，重點、待確認事項、待辦、決議的 `source_idx` 都指向存在的句子，`source_sec` 等於該句 `start_sec`（FAKE_LLM 範例＋管線測試；後端測試已在沙箱以替身環境執行，HTTP 版待 CI）
- [x] 2. 只有 1～2 個重點的短會議成功完成
- [x] 3. mock LLM 回傳 8 項待確認事項 → 保留前 5 項、狀態 `done`
- [x] 4. 舊會議照常顯示（重點無來源標籤、無待確認區塊、匯出不變）

「執行過什麼、沒執行什麼」的完整誠實清單在 [PR1-open-questions.md](PR1-open-questions.md) 第 4 節。

待解決問題見 [issues.md](issues.md)。
