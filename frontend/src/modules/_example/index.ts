/**
 * 範例模組（S0-B PR 4，規格書 §5.2 驗收 1「零修改擴充」）。
 *
 * 資料夾名稱以底線開頭，所以平常**不會被載入**。`npm run test:zero-mod` 會把它複製成 `modules/example/`，
 * 證明「只新增這個資料夾、不改任何既有檔案」就能：導覽列多一個連結、多一頁、列表與結果頁出現元件、
 * Mock 模式多一個假端點。也可以當成新模組的範本。
 */
import { registerSlot } from "../../slots";
import ExampleBadge from "./ExampleBadge";
import ExampleBanner from "./ExampleBanner";
import ExamplePage from "./ExamplePage";

registerSlot("nav.links", { id: "example", order: 150, to: "/example", label: "範例" });
registerSlot("routes", { id: "example", order: 900, path: "/example", component: ExamplePage });
registerSlot("list.rowBadges", { id: "example", order: 100, component: ExampleBadge,
  when: ({ meeting }) => meeting.status === "done" });
registerSlot("result.banner", { id: "example", order: 900, component: ExampleBanner });
