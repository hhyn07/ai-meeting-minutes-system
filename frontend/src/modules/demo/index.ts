/**
 * M06 示範模式（前端部分）。只登記，不修改任何共用檔。
 *
 * | 槽位 | id（order） | 說明 |
 * |---|---|---|
 * | list.empty | demo（100） | 列表空狀態的「載入示範會議」（有套用篩選時不顯示——那不是「還沒有任何會議」） |
 * | new.options | demo（900） | 新增頁的「載入示範會議」（按鈕是 type="button"，不會送出表單） |
 * | list.rowBadges | demo（50） | 「示範」徽章（meeting.is_demo） |
 * | result.banner | demo（950） | 結果頁說明這是示範資料（meeting.is_demo） |
 *
 * 按鈕只在後端 DEMO_MODE=true 時出現（GET /api/demo）。移除這個資料夾後，後端的 POST /api/demo 仍在，只是畫面上沒有入口。
 */
import { registerSlot } from "../../slots";
import { DemoBadge, DemoBanner, ListEmptyDemo, NewOptionsDemo } from "./Parts";

registerSlot("list.empty", { id: "demo", order: 100, component: ListEmptyDemo, when: ({ filtered }) => !filtered });
registerSlot("new.options", { id: "demo", order: 900, component: NewOptionsDemo });
registerSlot("list.rowBadges", { id: "demo", order: 50, component: DemoBadge, when: ({ meeting }) => Boolean(meeting.is_demo) });
registerSlot("result.banner", { id: "demo", order: 950, component: DemoBanner, when: ({ meeting }) => Boolean(meeting.is_demo) });
