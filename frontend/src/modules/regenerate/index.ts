/**
 * M05 重新生成與合併（前端部分）。只登記，不修改任何共用檔。
 *
 * | 槽位 | id（order／priority） | 說明 |
 * |---|---|---|
 * | result.headerActions | regenerate（150） | 「重新產生」按鈕與確認對話框；done 與重新生成中顯示，處理中停用 |
 * | result.banner | status（100，priority 10） | 重新生成中：覆蓋基線的進度框，下方仍顯示既有內容（唯讀） |
 * | result.banner | regenerate-failed（110） | 重新生成失敗（done 且 error_message 非空）：原因與「再試一次」 |
 * | result.banner | regenerate-stale（120） | 摘要可能過時（summary_stale）：提示並可重新產生 |
 *
 * 唯讀（K8）時沒有任何按鈕。移除這個資料夾後，後端的 POST /regenerate 仍在，只是畫面上沒有入口。
 */
import { registerSlot } from "../../slots";
import { FailureBanner, RegeneratingBanner, StaleBanner } from "./Banners";
import { RegenerateButton } from "./Regenerate";
import { failureOf, isRegenerating, isStale } from "./rules";

registerSlot("result.headerActions", {
  id: "regenerate", order: 150, component: RegenerateButton,
  when: ({ meeting }) => meeting.status === "done" || isRegenerating(meeting),
});
registerSlot("result.banner", {
  id: "status", order: 100, priority: 10, component: RegeneratingBanner,
  when: ({ meeting }) => isRegenerating(meeting),
});
registerSlot("result.banner", {
  id: "regenerate-failed", order: 110, component: FailureBanner,
  when: ({ meeting }) => failureOf(meeting) !== null,
});
registerSlot("result.banner", {
  id: "regenerate-stale", order: 120, component: StaleBanner,
  when: ({ meeting }) => isStale(meeting),
});
