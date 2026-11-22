# M03 音檔串流與播放器・來源跳轉

| 負責 | 等級 | 估算 | 規格 |
|---|---|---|---|
| 另一位同學（2026-11-20 起負責 M01～M06） | 必做 | 2.5 人天 | 規格書 v1.1 §5.5、K3、K5、K8、K10；§9（可及性、響應式） |

**目標：** 結果頁有音檔時，頂端固定顯示播放器；點任何來源標籤或逐字稿句子，從該句 `start_sec` 起播放；
播放時逐字稿標亮對應句並可自動捲動；沒有音檔（已刪除、或逐字稿輸入）時來源標籤仍可定位、不顯示播放器。
伺服器端提供支援 Range 的 `GET /api/meetings/{id}/audio`，拖曳進度時回 206。

**只新增檔案、不修改任何既有檔案**（K1／§3.1 的零修改擴充）：後端由 `main.py` 自動掛載 `routes/audio.py`；
前端由 `modules.ts` 自動載入 `modules/audio/index.ts`。移除這些檔案後，系統回到「只定位、不播放」的基線行為。

## PR 拆分與進度

| PR | 內容 | 狀態 | 文件 |
|---|---|---|---|
| 1 | 全部：`services/rangefile.py`、`routes/audio.py`、後端測試；前端 `modules/audio/`（播放器、句列、跟隨捲動、跳轉處理器、Mock）與測試 | 🟡 已完成，待在 Docker／CI 跑完整測試後合併（見 [issues.md](issues.md) M03-001、M03-002） | [PR1-audio-player.md](PR1-audio-player.md) |

## 驗收條件（§5.5）進度

| # | 條件 | 狀態 | 證據 |
|---|---|---|---|
| 1 | 點待辦的來源標籤：逐字稿捲到該句並標亮 | 🟡 程式與元件測試已寫；元件測試未能在沙箱執行 | `AudioPlayer.test.tsx`「結果頁整合」；基線的標亮行為由既有 `ResultPage.test.tsx` 覆蓋 |
| 2 | 有音檔時，播放起點＝該句 `start_sec`（±0.5 秒） | ✅ 純函式層已執行；🟡 元件層待 CI | `playback.test.ts` 的 `seekTarget`（已執行，22/22）；元件層 `seek(20)` 測試待 CI |
| 3 | 音檔已刪除或逐字稿輸入：仍可定位、不播放、不顯示播放器 | ✅ 後端 404 已執行；🟡 前端待 CI | `test_audio_route.py`（19/19，替身環境）；前端 `when: audio_available` 與整合測試待 CI |
| 4 | 拖曳進度時伺服器回 206 | ✅ 已在真實 HTTP 伺服器（uvicorn）以 curl 驗證 | [PR1](PR1-audio-player.md) 第 4.3 節。瀏覽器開發者工具＋nginx 代理的實測仍待做（M03-003） |

「執行過什麼、沒執行什麼」的完整誠實清單在 [PR1-audio-player.md](PR1-audio-player.md) 第 4 節。

待解決問題見 [issues.md](issues.md)。
