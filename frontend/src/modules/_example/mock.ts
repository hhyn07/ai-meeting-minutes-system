import { registerMock } from "../../mock/registry";

/** Mock 模式（npm run dev:mock）時才載入：模組自己的假端點。 */
registerMock("GET", "/api/example/hello", () => ({ message: "來自範例模組的假資料" }));
