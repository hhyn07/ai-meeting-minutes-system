# docs/ 文件索引

規格以根目錄的 [README.md](../README.md)（規格書 v1.1）為準；本資料夾放**開發過程的紀錄**。

## 結構

每個功能模組一個子資料夾，**有關該功能的一切都寫在它自己的資料夾內**。模組編號對應規格書 §4.1。

```
docs/
  README.md                ← 本檔
  modules/
    baseline/              v0.3 既有功能（不屬於任何新模組的問題記在這裡）
      issues.md
      BL-001-transcript-size.md  BL-001 修正：原因、修正、檢測、錯誤與處理、code review
    S0-A/                  後端接縫與共用欄位（成員 A）
      README.md            範圍、PR 拆分、進度
      PR1-routes-split.md  PR 1：重構內容、個別功能檢測、錯誤與處理、code review
      PR2-db-deps.md       PR 2：同上
      PR3-migrations.md    PR 3：同上
      PR4-hooks.md         PR 4：同上
    M01/                   語意驗證（成員 A）：README.md、PR1-backend.md、issues.md
    M05/                   重新生成與合併（成員 A）：README.md、PR1-merge.md、issues.md
      issues.md            待解決問題與改善紀錄
```

之後的模組（M01、M02、M05……）照同樣方式新增 `modules/<模組編號>/`。

## 每個模組資料夾要有的內容

| 檔案 | 內容 |
|---|---|
| `README.md` | 模組範圍、PR 拆分與目前進度 |
| `PR<n>-<主題>.md` | 每個 PR 一份：做了什麼、個別功能檢測（指令與結果）、**發生的錯誤與處理方式**、code review 結果 |
| `issues.md` | 待解決問題清單。每項有編號、狀態（未處理／處理中／已解決／移交）、處理紀錄（日期＋做了什麼）。**問題解決後不刪除**，改狀態並寫下怎麼解決的 |

## 其他

- 根目錄的 [prompt.txt](../prompt.txt) 依時間記錄給 AI 開發助手的指令原文。
- 規格書 T-2 規劃的 `docs/STATUS.md`、`docs/contracts/`、`docs/changes/`、`docs/decisions/` 由成員 B 建立，本結構不影響它們。
