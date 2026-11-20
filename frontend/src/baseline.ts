/**
 * 基線（v0.3 既有畫面）在槽位上的登記（K8）。由 main.tsx 在載入模組之前呼叫；
 * 不放在 modules/，所以任何模組壞掉都不會讓基線畫面消失。登記是冪等的。
 *
 * order 間隔 100，讓模組可以插在中間（例：M09 的「搜尋」用 order 150 放在兩個基線連結之間）。
 */
import MeetingList from "./pages/MeetingList";
import NewMeeting from "./pages/NewMeeting";
import { registerResultBaseline } from "./result/baseline";
import { ResultRoute } from "./result/ResultPage";
import { registerSlot, type NavLinkItem, type RouteItem } from "./slots";

export const BASELINE_NAV: NavLinkItem[] = [
  { id: "meetings", order: 100, to: "/", label: "會議列表" },
  { id: "new", order: 200, to: "/new", label: "新增會議" },
];

export const BASELINE_ROUTES: RouteItem[] = [
  { id: "meetings", order: 100, path: "/", component: MeetingList },
  { id: "new", order: 200, path: "/new", component: NewMeeting },
  { id: "meeting", order: 300, path: "/meetings/:id", component: ResultRoute },
];

export function registerBaseline(): void {
  BASELINE_NAV.forEach((it) => registerSlot("nav.links", it));
  BASELINE_ROUTES.forEach((it) => registerSlot("routes", it));
  registerResultBaseline();
}
