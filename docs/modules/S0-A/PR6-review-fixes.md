# S0 收尾：獨立 code review 的修正（S0-A＋S0-B）

| 項目 | 內容 |
|---|---|
| 日期 | 2026-11-20 |
| 分支 | `a/s0-review-fixes`（base＝`main`，含 S0-B PR 4） |
| 性質 | S0 全部完成後的獨立審查與修正；S0-A 剩下的 S0A-003、008、010 |
| 動到共用檔 | 是（`hooks.py`、`db/core.py`、`schemas.py`、`slots.ts` 等）；S0 的 PR 由 hhyn07 自行審核合併 |

## 1. 審查方式

S0 全部合併後（`910ab6e..e8064ec`），請一個**沒有看過實作過程**的獨立審查代理只讀已 commit 的程式碼，對照規格書 K1–K10、§5.1、§5.2 與 v0.3 原始檔，找正確性、契約、回歸、安全、CI 的問題，每項都要有具體情境。它在暫存副本跑過前後端測試與零修改腳本，沒有修改 repo。

結果：**沒有高嚴重度**；中 4 項、低 8 項。另外確認沒問題的：路由與 db 拆分逐項與 v0.3 等價、K3／K5／K6／K1 符合、readOnly 全部遵守、沒有 SQL injection 與 XSS、日誌衛生、沒有提交密鑰。

## 2. 修正

| # | 嚴重度 | 審查發現 | 處理 |
|---|---|---|---|
| 1 | 中 | 遷移裡用 `executescript()`／`commit()` 會結束執行器的交易：成功時啟動仍失敗；失敗時資料表已建立卻沒記錄，之後永遠起不來 | `up()` 拿到的連線只允許 `execute`／`executemany`，呼叫 `executescript`／`commit`／`rollback`／`close` 直接報錯；`ROLLBACK` 只在交易中執行，保留原本的例外；`migrations/__init__.py` 寫明規則 |
| 2 | 中 | 測試寫死「目前的完整清單」（掛載的路由模組、對外端點、前端模組必須是 `[]`），另一位同學只新增檔案也會讓 CI 變紅 | 改成子集合檢查（基線項目都在即可）；前端改測「底線開頭不載入、依名稱排序」；零修改測試的導覽列只檢查相對位置 |
| 3 | 中 | `add_meeting_view` 無法對外提供 K1 欄位（`is_demo` 等已在 dict 裡，加不進回應）；列表也沒有 K1 欄位 | `is_demo` 直接加進 `MeetingOut` 與 `MeetingListItem`（K1 寫明讀取者是列表）；其他資料庫欄位維持不外露。規則寫在下方 §3 |
| 4 | 中 | 槽位先選 priority 最高者再過濾 `when`：覆蓋項目不顯示時，基線也一起消失（例：M08 的編輯列只在 done 時覆蓋，轉寫中逐字稿一句都不顯示） | 改成先用 `when` 過濾、再取最高 priority；渲染時丟例外仍只會讓它自己消失（寫在 `slots.ts`） |
| 5 | 低 | Mock 的匯出／下載端點，註解說「讓連結點得下去」但 `<a href download>` 不經過 `fetch` | 改正註解；Mock 模式下這些連結會失敗是已知限制（PR3 文件） |
| 6 | 低 | 結果頁在同一路由內切換（另一場會議、另一個 `?seg=`）不會重新掛載，標亮與編輯表單會沿用；表單開著時可能把 A 的標題存到 B | 新增 `ResultRoute`：會議 id 或查詢參數改變就重新掛載；基線路由改用它 |
| 7 | 低 | 後處理器回傳錯的型別會讓整個摘要失敗；就地修改後才丟例外，改到一半的內容會留下 | 每一步拿深層複本；回傳型別不對就記錄並略過 |
| 8 | 低 | H-7：模組的摘要策略丟的例外訊息會原樣寫進 `error_message` 與日誌（可能含逐字稿） | 非 Gemini 的例外只記錄型別與檔名行號；`error_message` 為「摘要階段發生未預期的錯誤（型別）」 |
| 9 | 低 | K5：重點的 `source_sec` 照收呼叫端給的值，沒有依句子回填 | `save_summary` 依句子的 `start_sec` 回填（沒有時間戳記為 0.0）；句子不存在 → 來源未確認。M02 帶來源時直接受保護 |
| 10 | 低 | CI 沒有前端 lint | 加 ESLint 9＋typescript-eslint＋React Hooks 規則（`npm run lint`），接進 CI；全形空白（畫面文字刻意使用）與底線開頭的變數不算錯誤 |
| 11 | 低 | K3 契約測試只掃描一層、抓不到 `db` 的別名與子模組 | 改為遞迴掃描；任何 `x.get_meeting(`、從 db 匯入 `meetings` 都算違規；偵測器自測多 4 種寫法 |
| 12 | 低（未確認） | `currentSec` 在 ResultContext，M03 每秒更新 4 次時 1000 句會整頁重繪 | 只是推測，現在沒有播放器可以量測。記為 [S0B-008](../S0-B/issues.md)，M03 實作時用 Mock 的長會議實測，必要時把 `currentSec` 拆成獨立 context |

**S0-A 剩下的問題一併處理：**

| # | 處理 |
|---|---|
| S0A-003 | 新增 `test_no_single_level_fixed_path_under_meetings`：`/api/meetings/` 底下不得有單層固定路徑（會被 `/api/meetings/{meeting_id}` 搶先比對） |
| S0A-008 | 列表端點改為呼叫 `deps.scope()`，替換 `deps.scope` 立即生效；新增測試 |
| S0A-010 | `meeting_view` 改寫或刪除既有欄位 → 還原、它新增的欄位也移除、記錄警告（不含內容）。只做淺層比對，就地修改既有串列偵測不到（寫在 `hooks.py`） |

## 3. 給之後模組的規則（新增）

- **遷移：** `up(conn)` 只能逐條 `conn.execute()`；交易由執行器管理。
- **meeting_view：** 只能**新增**欄位。資料庫欄位（`owner_id`、`series_id`、`transcript_edited_at` 等）可以讀來計算，但不能直接外露；需要外露的 K1 欄位走契約變更（本次的 `is_demo` 就是這樣加的）。
- **覆蓋型槽位：** 可以用 `when` 決定什麼時候覆蓋，不顯示時會退回基線。
- **API 路徑：** 模組的端點不要放在 `/api/meetings/<固定字>`，改用 `/api/<模組>/…` 或 `/api/meetings/{id}/<子路徑>`。

## 4. 個別功能檢測

### 4.1 新增與修改的測試

| 檔案 | 內容 |
|---|---|
| `tests/test_s0_review_fixes.py`（新，11 項） | 遷移呼叫 `executescript`／`commit`／`rollback` 被拒絕且整步回滾、可重來；原本的例外保留；`is_demo` 出現在單場與列表；後處理器回傳錯型別被略過；就地修改後丟例外不外洩；未預期的摘要錯誤不含內容（`error_message` 與日誌都檢查）；重點秒數由伺服器回填、不存在的句子 → 來源未確認、沒有時間戳記 → 0.0 |
| `tests/test_hooks.py` | meeting_view 不能改寫或刪除既有欄位；拒絕時的日誌不含內容；外露欄位清單拿掉 `is_demo` |
| `tests/test_deps.py` | 替換 `deps.scope` 後列表立即只剩自己的會議（S0A-008） |
| `tests/test_routes_split.py` | 子集合檢查；`/api/meetings/` 下沒有單層固定路徑（S0A-003） |
| `tests/test_contract_access.py` | 遞迴掃描；別名與子模組寫法 |
| `src/slots.test.tsx` | 覆蓋項目不顯示時退回基線 |
| `src/result/ResultPage.test.tsx` | 切到另一場會議時重新讀取、不沿用編輯表單與標亮 |
| `src/modules.test.ts`、`src/zeroMod.test.tsx` | 不寫死目前的模組清單 |

### 4.2 破壞測試（拿掉修正，確認測試會失敗）

| 拿掉的修正 | 結果 |
|---|---|
| 遷移拿到原始連線 | 3 項失敗 ✅ |
| 後處理不複製 | 1 項失敗 ✅ |
| 錯誤訊息帶原文 | 1 項失敗 ✅ |
| 重點秒數不回填 | 2 項失敗 ✅ |
| 契約偵測只看 `db.` | 1 項失敗 ✅ |
| meeting_view 不還原既有欄位 | 2 項失敗 ✅ |
| 列表改回 `from ..deps import scope` | 1 項失敗 ✅ |
| 結果頁不重新掛載 | 1 項失敗 ✅ |
| 槽位先選 priority 再過濾 | 1 項失敗 ✅ |
| ESLint：故意寫一個在一般函式裡呼叫的 Hook | `react-hooks/rules-of-hooks` 報錯 ✅ |

### 4.3 結果

| 檢查 | 結果 |
|---|---|
| 後端本機（無 ffmpeg） | 191 passed、21 failed（都是缺 ffmpeg）、1 skipped |
| **後端 Docker（python:3.11-slim＋ffmpeg）** | **213 passed、0 failed** |
| 前端 `npm run lint` | ✅ 0 問題 |
| 前端 `tsc --noEmit` | ✅ |
| 前端 Vitest | ✅ 55 passed、5 skipped（零修改測試平常略過） |
| `npm run test:zero-mod`、`vite build` | ✅ 5 passed、建置包含範例模組、既有檔案沒被修改；建置成功 |

## 5. 發生的錯誤與處理方式

| # | 錯誤 | 原因 | 處理方式 | 狀態 |
|---|---|---|---|---|
| E1 | 新測試「後處理器回傳錯型別被略過」第一次失敗 | 測試拿「原本的輸出」比對，但基線的後處理 100 也會執行（把不存在的來源清掉） | 改成和「只有基線時的結果」比對 | ✅ 已解決 |
| E2 | 用 Bash heredoc 一次套用多處修改時，指令解析失敗（`unexpected EOF`） | 內嵌的 Python 字串太長、引號太多 | 改成先寫成暫存的 Python 腳本再執行；沒有任何檔案被改到一半 | ✅ 已解決 |
| E3 | ESLint 第一次執行有 6 個錯誤 | 5 個是畫面文字刻意使用的全形空白、1 個是型別推斷用的 `infer _C` | 規則設定：JSX 文字與字串內的全形空白、底線開頭的名稱不算錯誤；沒有改任何畫面文字 | ✅ 已解決 |

## 6. Code review（本次修正本身）

| # | 等級 | 發現 | 結論 |
|---|---|---|---|
| CR-1 | 注意 | `_MigrationConn` 用 `__getattr__` 轉送：`isinstance(conn, sqlite3.Connection)` 會是 False | 現有遷移都只呼叫 `execute`，不受影響；寫在類別說明裡 |
| CR-2 | 確認 | 後處理每一步做深層複本 | `LLMOutput` 很小（數十個項目），成本可忽略 |
| CR-3 | 注意 | H-7 修正後，摘要階段的未預期錯誤在日誌裡只有型別與檔名行號，除錯時資訊變少 | 這是 H-7 的取捨；Gemini 的錯誤訊息（已整理過、不含內容）照舊保留 |
| CR-4 | 確認 | `ResultRoute` 以 id＋查詢參數當 key，切換時會重新讀取一次 | 正是要的行為；同一場會議只改 `?tab=` 也會重新讀取，成本是一次 GET |
| CR-5 | 確認 | 新增的 ESLint 相依套件只在 devDependencies，不影響正式映像大小（建置階段才用到） | OK |
