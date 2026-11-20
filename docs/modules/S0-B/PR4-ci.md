# S0-B PR 4：CI、零修改擴充驗收、前端 Dockerfile 用 lock 檔

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0b-ci`（base＝`main`，含 S0-B PR 3） |
| 性質 | 驗收與自動化；不改功能 |
| 動到共用檔 | `frontend/Dockerfile`、`frontend/package.json`；新增 `.github/workflows/ci.yml` |

## 1. 做了什麼

### 1.1 零修改擴充驗收（§5.2 驗收 1）

| 檔案 | 內容 |
|---|---|
| `src/modules/_example/` | 範例模組：`index.ts`（登記導覽連結、路由、`list.rowBadges`、`result.banner`）、`ExamplePage.tsx`、`ExampleBadge.tsx`、`ExampleBanner.tsx`（用 `useResult()`）、`api.ts`（模組自己的 API）、`mock.ts`（模組自己的假端點）。底線開頭，**平常不載入**；也是新模組的範本 |
| `src/zeroMod.test.tsx` | 只在 `ZERO_MOD=1` 時執行（平常的 `npm test` 會略過）。走正式流程（預設的 `loadModules()`、`installMock()`），驗證：兩個 `.ts` 都被自動載入、導覽列「會議列表／範例／新增會議」、列表頁出現徽章、結果頁出現橫幅（拿得到 ResultContext）、可進入 `/example` 且資料來自模組的假端點 |
| `scripts/zero-mod-check.mjs`（`npm run test:zero-mod`） | 記下 git 追蹤檔案的狀態 → 把 `_example` 複製成 `example`（**只新增一個資料夾**）→ 跑上面的測試、型別檢查、建置，並確認建置結果包含範例模組 → **確認沒有任何既有檔案被修改** → 不論成敗都刪掉 `example/` 與建置輸出 |

這樣做（而不是讓 `_example` 一直被載入）是為了不讓範例出現在正式畫面上（S0B-001）。

### 1.2 CI（`.github/workflows/ci.yml`）

每次 push 與 PR 都跑兩個工作：

| 工作 | 步驟 |
|---|---|
| backend | Python 3.11（與 Dockerfile 相同）、pip 快取、安裝 ffmpeg、`pytest -q` |
| frontend | Node 20（與 Dockerfile 相同）、npm 快取、`npm ci`、`npm run typecheck`、`npm test`、`npm run build`、`npm run test:zero-mod` |

後端改由 CI 跑完整測試（有 pip 快取），也解決本機 Docker 驗證每次重新下載要 8 分鐘的問題（S0A-011）。

**前端 lint：** 規格書寫「前端 lint」。目前以 `tsc --noEmit`（`strict`、`noUnusedLocals`、`noUnusedParameters`）作為靜態檢查，沒有另外加 ESLint——加 ESLint 需要選規則集，屬於團隊慣例的決定，記為 [S0B-006](issues.md)。

### 1.3 前端 Dockerfile（S0B-002）

`COPY package.json package-lock.json ./` ＋ `npm ci`：映像、本機、CI 都裝 lock 檔裡的確切版本。

## 2. 個別功能檢測

| 檢測 | 結果 |
|---|---|
| `npm run test:zero-mod`（本機） | ✅ 5 項通過；建置包含範例模組；既有檔案沒有任何修改；`example/` 與建置輸出已刪除 |
| 破壞測試：讓 `modules.ts` 不載入 `example` | ✅ 驗收失敗（5 項都失敗），證明這個驗收真的在檢查自動載入；已還原 |
| 平常的 `npm test` | ✅ 53 passed、5 skipped（零修改測試被略過） |
| `ci.yml` 格式 | ✅ 以 YAML 解析器讀取，兩個工作與步驟正確 |
| 乾淨的 `node:20` 容器照 CI 步驟（`npm ci`、typecheck、test、build） | ✅ `npm ci` 成功、型別檢查 0 錯誤、53 passed／5 skipped、建置成功 |
| `docker build ./frontend`（新的 Dockerfile） | ✅ 建置成功（`npm ci` 用 lock 檔；檢查完已刪除映像） |
| 後端 CI 步驟 | 與之前每個 PR 在 `python:3.11-slim`＋ffmpeg 容器內跑的相同（S0-A PR 5b：199 passed） |

**沒有驗證到的：** GitHub Actions 本身的執行結果。這台電腦沒有 `gh`，瀏覽器也沒有登入 GitHub，所以無法查看 Actions 頁面；合併後請到 repo 的 **Actions** 分頁確認兩個工作都是綠色（[S0B-007](issues.md)）。

## 3. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 型別檢查：`zeroMod.test.tsx` 找不到 `process` | 前端沒有安裝 Node 的型別（`@types/node`），測試卻要讀環境變數 | 改用 `globalThis.process?.env` 並加上最小的型別註記；不為了一行程式新增套件 | ✅ 已解決 |

## 4. Code review

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 確認 | 零修改檢查只比對 `frontend/` 底下 git 追蹤的檔案 | 範例模組只可能影響前端；比對範圍與規格書的驗收一致 |
| CR-2 | 注意 | 檢查是「執行前後狀態相同」，若執行前就有未 commit 的修改，修改本身不會被當成違規 | CI 是乾淨的 checkout，不受影響；本機執行時要知道這點（寫在腳本註解） |
| CR-3 | 確認 | `_example` 會被 `tsc` 型別檢查（在 `src/` 底下） | 好處：範本不會壞掉；它不會被載入，也不會進正式建置（PR 3 已驗證正式建置的內容） |
| CR-4 | 注意 | CI 沒有跑 `docker compose build` | 映像建置在本 PR 手動驗證；要不要每次 CI 都建映像（較慢）留給團隊決定，記在 S0B-006 |
