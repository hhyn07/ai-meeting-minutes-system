# M03 待解決問題與改善紀錄

狀態：未處理／處理中／已解決／移交。問題解決後不刪除，改狀態並寫下怎麼解決的。

| 編號 | 狀態 | 問題 | 處理紀錄 |
|---|---|---|---|
| M03-001 | 未處理 | 前端元件測試 `AudioPlayer.test.tsx`（33 個 `it`）、`npm run lint／typecheck／build／test:zero-mod` 未能在沙箱執行（無網路、無 vitest／jsdom／`@types/react`） | 2026-11-22：純邏輯測試（26 個）已用替身執行並通過；其餘須在 Docker／CI 執行。**若 CI 紅燈，先看這份測試與型別檢查** |
| M03-002 | 未處理 | 後端 `test_audio_integration.py` 與既有全部後端測試（含 OpenAPI 快照、`test_routes_split`、`test_contract_access`）未以真實 FastAPI 執行；`test_audio_route.py` 只用 FastAPI 替身跑過 | 2026-11-22：`rangefile` 測試 60 個以真實 starlette 通過；路由測試 19 個以替身通過；其餘待 CI。預期不受影響的理由見 [PR1 4.2](PR1-audio-player.md) |
| M03-003 | 未處理 | nginx 代理是否轉送 `Range` 未實測（規格 §5.5 要求驗收時實測） | 指令見 [PR1 4.2](PR1-audio-player.md)。若回 200 而不是 206：在 `nginx.conf` 的 `/api/` 區塊加 `proxy_set_header Range $http_range; proxy_set_header If-Range $http_if_range;`，並走契約變更流程（§8.3），因為 `nginx.conf` 是共用檔 |
| M03-004 | 未處理（低） | 回應建立後、串流開始前連線中斷時，檔案握把要等垃圾回收才關閉 | 影響極小（單機、單一 worker）。若要處理：改用 starlette `BackgroundTask` 在回應結束時關閉 |
| M03-005 | 未處理（低） | `ResultContext.currentSec` 每秒更新 1 次，會使結果頁（含未記憶化的逐字稿列）每秒重繪一次 | 規格允許 ≤ 4 次／秒，已取下限。若 1000 句以上的會議播放時卡頓：把 `currentSec` 拆成獨立 context，或將句列 `React.memo`（需改 S0-B 的 `result/`，走契約變更） |
| M03-006 | 已知限制 | Gemini 的時間戳記是近似值（規格 O-8），所以「播放起點＝該句 `start_sec`」不保證聽到的就是該句開頭 | 依規格改寫驗收；真實 API 冒煙屬 T-1 |
| M03-007 | 未處理 | 瀏覽器實測（拖曳進度、手機寬度、鍵盤、各瀏覽器自動播放政策）未做 | 步驟見 [PR1 4.2](PR1-audio-player.md) |
