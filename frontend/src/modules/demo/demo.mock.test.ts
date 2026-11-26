/** M06 Mock：GET／POST /api/demo 的行為比照後端（驗收 3：載入 3 次得到 3 場獨立會議；刪除其中一場不影響其他）。 */
import { beforeEach, describe, expect, it } from "vitest";
import { ApiError, deleteMeeting, getMeeting, listMeetings } from "../../api";
import { handleMock } from "../../mock";
import { liveMockMeeting, registerBaselineMocks, resetMockData } from "../../mock/baseline";
import { _resetMocks } from "../../mock/registry";
import { getDemoStatus, loadDemoMeeting } from "./api";
import { _setMockDemoEnabled, registerDemoMock } from "./mock";

beforeEach(() => {
  _resetMocks();
  registerBaselineMocks();
  registerDemoMock();
  resetMockData();
  _setMockDemoEnabled(true);
  window.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => handleMock(String(input), init)) as typeof fetch;
});

describe("Mock /api/demo", () => {
  it("GET 回報 DEMO_MODE；關閉時 POST 回 403 DEMO_DISABLED 且不新增會議", async () => {
    expect(await getDemoStatus()).toEqual({ enabled: true });
    const before = (await listMeetings({ limit: 50, offset: 0 })).total;
    _setMockDemoEnabled(false);
    expect(await getDemoStatus()).toEqual({ enabled: false });
    await expect(loadDemoMeeting()).rejects.toMatchObject({ status: 403, code: "DEMO_DISABLED" });
    expect((await listMeetings({ limit: 50, offset: 0 })).total).toBe(before);
    expect(ApiError).toBeDefined();
  });

  it("POST 回 201 與一場 done 的示範會議；GET 取得的是完整內容", async () => {
    const r = await loadDemoMeeting();
    expect(r.status).toBe("done");
    const m = await getMeeting(r.id);
    expect(m.is_demo).toBe(true);
    expect(m.status).toBe("done");
    expect(m.title.endsWith("（示範）")).toBe(true);
    expect(m.transcript.length).toBeGreaterThanOrEqual(40);
    expect(m.audio_available).toBe(true);
    expect(m.input_type).toBe("audio");
  });

  it("列表以 is_demo 標示示範會議，其他會議不受影響", async () => {
    const r = await loadDemoMeeting();
    const { items } = await listMeetings({ limit: 50, offset: 0 });
    expect(items.find((i) => i.id === r.id)?.is_demo).toBe(true);
    expect(items.filter((i) => i.id !== r.id).every((i) => !i.is_demo)).toBe(true);
  });

  it("驗收 3：載入 3 次得到 3 場獨立會議；刪除其中一場不影響其他", async () => {
    const ids = [(await loadDemoMeeting()).id, (await loadDemoMeeting()).id, (await loadDemoMeeting()).id];
    expect(new Set(ids).size).toBe(3);
    const before = await Promise.all(ids.map((i) => getMeeting(i)));
    await deleteMeeting(ids[1]);
    await expect(getMeeting(ids[1])).rejects.toMatchObject({ status: 404 });
    expect(await getMeeting(ids[0])).toEqual(before[0]);
    expect(await getMeeting(ids[2])).toEqual(before[2]);
  });

  it("三場的內容各自獨立：直接改記憶體中的一場（getMeeting 回傳的是複本，改複本證明不了什麼），另一場不受影響", async () => {
    const a = (await loadDemoMeeting()).id;
    const b = (await loadDemoMeeting()).id;
    liveMockMeeting(a)!.transcript[0].text = "改過";
    liveMockMeeting(a)!.action_items![0].task = "改過";
    expect(liveMockMeeting(b)!.transcript[0].text).not.toBe("改過");
    expect(liveMockMeeting(b)!.action_items![0].task).not.toBe("改過");
  });

  it("可以刪除示範會議（驗收 1 的「刪除」）", async () => {
    const r = await loadDemoMeeting();
    await deleteMeeting(r.id);
    await expect(getMeeting(r.id)).rejects.toMatchObject({ status: 404 });
  });
});
