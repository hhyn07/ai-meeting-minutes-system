# docs/ 文件索引

規格以根目錄的 [README.md](../README.md)（規格書 v1.1）為準；本資料夾放**開發過程的紀錄**。

## 分工（2026-11-20 變更）

規格書 v1.1 §4.1、§8.1 的 A／B 分工已不適用，改為：

| 負責人 | 範圍 |
|---|---|
| hhyn07 | S0 全部：S0-A（後端接縫與共用欄位）、S0-B（前端接縫與 Mock） |
| 另一位同學 | M01～M06 |

M01、M02、M05 的 PR 1 是 hhyn07 在分工變更前完成的，之後由另一位同學接手。這三份**沒有合併進 `main`**，程式與文件（`docs/modules/M01/` 等）在分支 `a/m01-validation`、`a/m05-merge`（已推上 GitHub）與 `a/m02-schema`（只在 hhyn07 本機，M02 的檔案尚未 commit）。M01、M02 已於 2026-11-21 從目前的程式重新實作（見 `docs/modules/M01/`、`docs/modules/M02/`）。

- **順序：** S0 全部完成後，另一位同學才開始 M01～M06。
- **審核：** S0 的 PR 由 hhyn07 自行審核合併，不需另一位同學審核。

## 結構

每個功能模組一個子資料夾，**有關該功能的一切都寫在它自己的資料夾內**。模組編號對應規格書 §4.1。

```
docs/
  README.md                ← 本檔
  modules/
    baseline/              v0.3 既有功能（不屬於任何新模組的問題記在這裡）
      issues.md
      BL-001-transcript-size.md  BL-001 修正：原因、修正、檢測、錯誤與處理、code review
    S0-A/                  後端接縫與共用欄位（hhyn07）
      README.md            範圍、PR 拆分、進度
      PR1-routes-split.md  PR 1：重構內容、個別功能檢測、錯誤與處理、code review
      PR2-db-deps.md       PR 2：同上
      PR3-migrations.md    PR 3：同上
      PR4-hooks.md         PR 4：同上
      PR5a-fake-llm.md     PR 5a：FAKE_LLM、generated_at、template 欄位
      PR5b-key-points.md   PR 5b：key_points 物件形狀（K6）
      PR6-review-fixes.md  S0 收尾：獨立 code review 的修正（含 S0-B 的前端修正）
      issues.md            待解決問題與改善紀錄
    S0-B/                  前端接縫與 Mock（hhyn07）
      README.md            範圍、PR 拆分、進度
      PR1-slots.md         PR 1：API 拆分、槽位、模組自動載入、Vitest
      PR2-result-page.md   PR 2：拆結果頁、ResultContext、列表與新增頁的槽位
      PR3-mock.md          PR 3：Mock 層（npm run dev:mock）
      PR4-ci.md            PR 4：CI、零修改擴充驗收、Dockerfile 用 lock 檔
      issues.md            待解決問題與改善紀錄
    M01/                   語意驗證（另一位同學）
      README.md            範圍、PR 拆分、驗收進度
      PR1-validation.md    PR 1：規則、設定、決定、檢測、錯誤與處理、code review
      issues.md            待解決問題與改善紀錄
    M02/                   待確認事項與重點來源（另一位同學）
      README.md            範圍、PR 拆分、驗收進度
      PR1-open-questions.md  PR 1：做了什麼、決定、錯誤與處理、檢測（含尚未執行的項目）、code review
      issues.md            待解決問題與改善紀錄
    M03/                   音檔串流與播放器・來源跳轉（另一位同學）
      README.md            範圍、PR 拆分、驗收進度
      PR1-audio-player.md  PR 1：做了什麼、決定、錯誤與處理、檢測（含沒執行的項目）、code review
      issues.md            待解決問題與改善紀錄
    M04/                   人工編輯・鎖定（另一位同學）
      README.md            範圍、API、決定、契約變更、驗證證據（含沒執行的項目）、交接
      PR1-editing.md       PR 1：做了什麼、測試中找到的缺陷與處理、檢測結果、code review
      issues.md            待解決問題與改善紀錄
    M05/                   重新生成與合併（另一位同學）
      README.md            範圍、流程、合併規則、API、決定、驗證證據（含沒執行的項目）、交接
      PR1-regenerate.md    PR 1：做了什麼、測試中找到的問題與處理、code review
      issues.md            待解決問題與改善紀錄
    M06/                   示範模式（另一位同學）
      README.md            範圍、驗收、契約測試、API、決定、驗證證據（含沒執行的項目）、交接
      PR1-demo.md          PR 1：做了什麼、測試中找到的問題與處理、code review
      issues.md            待解決問題與改善紀錄
    UI-Redesign/           前端 UI/UX 視覺重構（設計系統、測試契約、驗證證據、手動檢查清單）
      README.md
      issues.md
  changes/                 契約變更紀錄（規格書 §8.3：動到共用檔必須寫在這裡）
    2026-11-23-m04-item-fields-and-patch.md
    2026-11-24-m05-regeneration-seams.md
    2026-11-25-m06-demo-mode.md
    2026-11-27-ui-redesign.md
```

前端模組的寫法另見 [`frontend/src/modules/README.md`](../frontend/src/modules/README.md)。

之後的模組（S0-B、M01～M06……）照同樣方式新增 `modules/<模組編號>/`。

## 每個模組資料夾要有的內容

| 檔案 | 內容 |
|---|---|
| `README.md` | 模組範圍、PR 拆分與目前進度 |
| `PR<n>-<主題>.md` | 每個 PR 一份：做了什麼、個別功能檢測（指令與結果）、**發生的錯誤與處理方式**、code review 結果 |
| `issues.md` | 待解決問題清單。每項有編號、狀態（未處理／處理中／已解決／移交）、處理紀錄（日期＋做了什麼）。**問題解決後不刪除**，改狀態並寫下怎麼解決的 |

## 其他

- 根目錄的 [prompt.txt](../prompt.txt) 依時間記錄給 AI 開發助手的指令原文。
- 規格書 T-2 規劃的 `docs/STATUS.md`、`docs/contracts/`、`docs/changes/`、`docs/decisions/` 原本由成員 B 建立（新分工尚未指定 T-2 的負責人），本結構不影響它們。
