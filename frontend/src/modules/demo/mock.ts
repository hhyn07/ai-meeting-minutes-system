/**
 * M06 Mock 模式（npm run dev:mock）：GET／POST /api/demo，行為比照後端。
 *
 * POST 的做法：先用基線的 POST /api/meetings 建立一場記憶體中的會議（所以列表、刪除、其他模組的 Mock 都照常運作），
 * 再用 liveMockMeeting() 把內容換成示範資料——不修改任何共用的 Mock 檔。每次呼叫都是新的一場（獨立的物件）。
 * 音檔：M03 的 Mock 對任何會議 id 都能產生測試音檔，所以 audio_available 為 true 就會出現播放器。
 */
import { liveMockMeeting } from "../../mock/baseline";
import { findMock, MockError, registerMock } from "../../mock/registry";
import { DEMO_RAW } from "./demoData";
import { buildDemoMeeting } from "./demoMeeting";

let enabled = true;

/** 測試用：模擬 DEMO_MODE 開關。 */
export function _setMockDemoEnabled(on: boolean): void {
  enabled = on;
}

export function registerDemoMock(): void {
  registerMock("GET", "/api/demo", () => ({ enabled }));

  registerMock("POST", "/api/demo", async () => {
    if (!enabled) throw new MockError(403, "DEMO_DISABLED", "示範模式未啟用：請在 .env 設定 DEMO_MODE=true 並重新啟動服務");
    const create = findMock("POST", "/api/meetings")?.handler;
    if (!create) throw new MockError(500, "DEMO_UNAVAILABLE", "示範資料無法載入（Mock 沒有基線的建立端點）");
    const fd = new FormData();
    fd.set("transcript_text", "示範");
    fd.set("title", "示範");
    const res = await create({ method: "POST", path: "/api/meetings", params: {}, query: new URLSearchParams(), body: fd });
    const id = (res as [number, { id: string }])[1].id;
    const live = liveMockMeeting(id);
    if (!live) throw new MockError(500, "DEMO_UNAVAILABLE", "示範資料無法載入");
    Object.assign(live, structuredClone(buildDemoMeeting(DEMO_RAW, id)));
    return [201, { id, status: "done" }];
  });
}

registerDemoMock();
