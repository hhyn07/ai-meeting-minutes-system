# S0-B 待解決問題

狀態：🔴 未處理｜🟡 處理中｜🟢 已解決｜➡️ 移交。問題解決後**不刪除**，改狀態並在「處理紀錄」寫下怎麼解決的。

| # | 問題 | 狀態 | 預計處理 |
|---|---|---|---|
| S0B-001 | 規格書要求「只新增 `modules/_example/` 就生效」的零修改擴充驗收，但範例模組若真的被載入，正式畫面也會出現它 | 🟢 | PR 1 先讓底線開頭的資料夾不載入；PR 4 以測試在建置時暫時加入範例模組來驗收，不讓它進正式版 |
| S0B-002 | `frontend/Dockerfile` 只複製 `package.json` 後 `npm install`，沒有用 PR 1 新增的 `package-lock.json`，Docker 映像與本機可能裝到不同版本（類似 BL-002） | 🟢 | PR 4 做 CI 時一併改成 `COPY package*.json` ＋ `npm ci` |
| S0B-003 | `/api/health` 的 `fake_llm` 為真時，前端仍可能顯示「未設定金鑰」（[S0A-014](../S0-A/issues.md)） | 🟢 | PR 2 已解決（見處理紀錄） |
| S0B-005 | 逐字稿每一句都經過 `<Slot>`（含錯誤邊界），60 分鐘會議約 1000 句，效能未量測（PR2 CR-3） | 🟢 | PR 3 量測：約 40 ms（見處理紀錄） |
| S0B-006 | 前端沒有 ESLint（目前以 `tsc` strict 作為靜態檢查）；CI 沒有每次建置 Docker 映像 | 🟡 | ESLint 已在 S0-A PR 6 加上（建議規則＋React Hooks）；CI 是否每次建置映像仍待 hhyn07 決定 |
| S0B-007 | GitHub Actions 的實際執行結果無法從這台電腦確認（沒有 `gh`、瀏覽器沒有登入 GitHub） | 🔴 | 合併後請 hhyn07 到 repo 的 Actions 分頁確認；失敗的話把錯誤貼回來 |
| S0B-008 | `currentSec` 放在 ResultContext：M03 每秒更新 4 次時，1000 句的逐字稿可能整頁重繪（審查第 12 項，**未確認**） | 🔴 | 移交 M03：實作播放器時用 Mock 的長會議（`demo-long`）量測，必要時把 `currentSec` 拆成獨立 context |
| S0B-004 | 開發伺服器（Vite）沒有 favicon，瀏覽器主控台有一個 `/favicon.ico` 404 | 🔴 | 既有現象（v0.3 就沒有），不影響功能；之後有圖示再補 |

## 處理紀錄

### 2026-11-20
- 建立本清單（S0-B PR 1 期間發現 S0B-001～004）。
- **S0B-003 → 🟢（PR 2）**：結果頁顯示藍色「開發模式（FAKE_LLM）」提示，並在 FAKE_LLM 開啟時不顯示「未設定金鑰」；新增頁同樣不顯示。由 `ResultPage.test.tsx` 驗證。
- PR 2 code review 新增 S0B-005。
- **S0B-005 → 🟢（PR 3）**：Mock 模式的 1000 句長會議，切到逐字稿分頁到 DOM 完成 40～44 ms（5 次；開發模式；不含繪製）。不需要改成虛擬捲動。
- **S0B-001 → 🟢（PR 4）**：`_example` 保持不載入；`npm run test:zero-mod` 把它複製成 `example` 再驗收，跑完刪除。
- **S0B-002 → 🟢（PR 4）**：前端 Dockerfile 改為 `COPY package*.json` ＋ `npm ci`，映像建置成功。
- PR 4 新增 S0B-006、S0B-007。
- **S0B-006 → 🟡（S0-A PR 6）**：加上 ESLint 並接進 CI。
- 獨立審查新增 S0B-008（移交 M03）。
