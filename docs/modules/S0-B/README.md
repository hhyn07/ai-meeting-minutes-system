# S0-B 前端接縫與 Mock

| 負責 | 等級 | 估算 | 規格 |
|---|---|---|---|
| hhyn07（2026-11-20 起負責 S0 全部） | 必做 | 3 人天 | 規格書 v1.1 §3.3、§3.4（K8）、§5.2 |

**目標：** 讓之後的前端模組只靠「新增 `src/modules/<模組>/`」就能加畫面，不用改共用檔；沒有後端也能開發（Mock）。

## PR 拆分與進度

每個 PR 都以 `main` 為 base（不再疊加，見 [S0A-013](../S0-A/issues.md)）。

| PR | 內容 | 狀態 | 文件 |
|---|---|---|---|
| 1 | `api/`（`http.ts`、`types.ts`、`meetings.ts`）、`slots.ts`＋`<Slot>`、`modules/*` 自動載入、導覽列與路由改走槽位、Vitest | ✅ 已合併進 `main`（分支 `a/s0b-slots`，本機 `--no-ff` merge） | [PR1-slots.md](PR1-slots.md) |
| 2 | 拆結果頁：`ResultPage`、`ResultContext`、`SummaryTab`（四個區塊經 `result.summary.sections` 登記）、`TranscriptTab`（句列經 `result.transcript.row`）、其餘 result.* 槽位、`?seg=`／`?tab=` 深層連結；列表與新增頁的槽位 | ✅ 已合併進 `main`（分支 `a/s0b-result`） | [PR2-result-page.md](PR2-result-page.md) |
| 3 | Mock 層（`VITE_MOCK=1` 攔截 `/api/*`，各模組 `mock.ts`；done／轉寫中／failed 三種 fixtures） | ✅ 已合併進 `main`（分支 `a/s0b-mock`） | [PR3-mock.md](PR3-mock.md) |
| 4 | CI（後端 pytest、前端型別檢查、build、Vitest；lint 在 S0-A PR 6 加上）＋零修改擴充驗收（`modules/_example`） | ✅ 已合併進 `main`（分支 `a/s0b-ci`） | [PR4-ci.md](PR4-ci.md) |

S0-A PR 5b（`key_points` 物件形狀，K6）已在 PR 1 之後合併：PR 1 起前端已能同時顯示字串與物件形狀的重點（[S0A-006](../S0-A/issues.md)）。

## 驗收條件（§5.2）進度

- [x] 零修改擴充測試：只新增 `modules/example/`（由 `_example` 複製），列表頁、結果頁顯示其元件、可進入其路由、既有檔案不變（PR 4，`npm run test:zero-mod`）
- [x] `VITE_MOCK=1`、不啟動後端時可瀏覽列表、三種狀態的結果頁、新增頁（PR 3：`mock.test.tsx`＋瀏覽器實測）
- [x] 拆分後的結果頁以 v0.3 流程逐項比對無差異（PR 2：自動化 16 項＋瀏覽器實測；刻意的畫面差異列在 PR2 §1.5）
- [ ] CI 全綠（PR 4 建立 CI、PR 6 加上 lint；同樣的步驟在本機與乾淨容器都通過；**GitHub Actions 上的實際結果尚未確認**，見 S0B-007）

待解決問題見 [issues.md](issues.md)。

獨立 code review 後的前端修正（槽位覆蓋＋when 退回基線、結果頁切換時重新掛載、ESLint）寫在 [S0-A PR6-review-fixes.md](../S0-A/PR6-review-fixes.md)。
