/**
 * M01 語意驗證（前端部分）：當多數待辦與決議的來源未能確認時，在結果頁頂端顯示提醒橫幅。
 * 後端欄位 unverified_ratio 由 backend/app/plugins/validation.py 的 meeting_view 提供。
 */
import { registerSlot } from "../../slots";
import UnverifiedBanner, { showUnverifiedBanner } from "./Banner";

registerSlot("result.banner", {
  id: "unverified",
  order: 150,
  component: UnverifiedBanner,
  when: ({ meeting }) => showUnverifiedBanner(meeting),
});
