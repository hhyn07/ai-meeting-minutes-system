/** S0-B PR 3：Mock 層（§5.2 驗收 2：VITE_MOCK=1、不啟動後端時可瀏覽列表、三種狀態的結果頁、新增頁）。 */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { getMeeting, listMeetings, request, setActionDone } from "../api";
import { registerBaseline } from "../baseline";
import { _restoreSlots, _snapshotSlots } from "../slots";
import { resetMockData } from "./baseline";
import { handleMock, installMock, registerMock } from "./index";
import { _resetMocks } from "./registry";

const realFetch = window.fetch;
let savedSlots: ReturnType<typeof _snapshotSlots>;

beforeAll(() => {
  // 不能讓測試真的連網：沒被攔截的請求一律失敗
  window.fetch = vi.fn(async () => { throw new Error("測試中不應送出真正的請求"); }) as typeof fetch;
});
beforeEach(async () => {
  savedSlots = _snapshotSlots();
  _resetMocks();
  await installMock({ delayMs: 0, showBadge: false });
});
afterEach(() => {
  _restoreSlots(savedSlots);
  cleanup();
  resetMockData();
  window.fetch = realFetch;
  window.fetch = vi.fn(async () => { throw new Error("測試中不應送出真正的請求"); }) as typeof fetch;
});

describe("假端點", () => {
  it("列表：依日期新到舊、狀態篩選、分頁", async () => {
    const all = await listMeetings({ limit: 20, offset: 0 });
    expect(all.total).toBe(4);
    expect(all.items.map((m) => m.id)).toEqual(["demo-done", "demo-transcribing", "demo-failed", "demo-long"]);
    expect((await listMeetings({ limit: 20, offset: 0, status: "failed" })).items.map((m) => m.id)).toEqual(["demo-failed"]);
    expect((await listMeetings({ limit: 2, offset: 2 })).items).toHaveLength(2);
  });

  it("形狀符合 K1、K6：重點是物件、有 template", async () => {
    const m = await getMeeting("demo-done");
    expect(m.template).toBe("general");
    expect(m.summary!.key_points[0]).toEqual({ text: "前端畫面本週完成初版", source_idx: 1, source_sec: 5 });
  });

  it("錯誤用統一格式（K10）：找不到 404、處理中刪除 409、沒有處理器 404", async () => {
    await expect(getMeeting("nope")).rejects.toMatchObject({ code: "NOT_FOUND", status: 404 });
    await expect(request("/api/meetings/demo-transcribing", { method: "DELETE" }))
      .rejects.toMatchObject({ code: "INVALID_STATE", status: 409, message: "會議處理中，無法刪除" });
    await expect(request("/api/unknown")).rejects.toMatchObject({ code: "NOT_FOUND" });
  });

  it("勾選待辦、重試、刪除會改變記憶體資料", async () => {
    expect((await setActionDone("demo-done", 1, true)).is_done).toBe(true);
    expect((await getMeeting("demo-done")).action_items![0].is_done).toBe(true);
    await request("/api/meetings/demo-failed/retry", { method: "POST" });
    expect((await getMeeting("demo-failed")).status).toBe("done");
    await request("/api/meetings/demo-done", { method: "DELETE" });
    await expect(getMeeting("demo-done")).rejects.toMatchObject({ status: 404 });
  });

  it("模組可以登記自己的假端點，也可以覆蓋基線的", async () => {
    registerMock("GET", "/api/search", ({ query }) => ({ q: query.get("q"), items: [] }));
    registerMock("GET", "/api/meetings/:id", ({ params }) => ({ id: params.id, overridden: true }));
    expect(await (await handleMock("/api/search?q=預算")).json()).toEqual({ q: "預算", items: [] });
    expect(await (await handleMock("/api/meetings/abc")).json()).toEqual({ id: "abc", overridden: true });
  });

  it("處理器自己出錯 → 500 統一格式，不會讓前端整個掛掉", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    registerMock("GET", "/api/boom", () => { throw new Error("x"); });
    const r = await handleMock("/api/boom");
    expect(r.status).toBe(500);
    expect((await r.json()).error.code).toBe("MOCK_ERROR");
  });
});

describe("沒有後端也能瀏覽（§5.2 驗收 2）", () => {
  beforeEach(() => registerBaseline());
  const at = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

  it("列表頁", async () => {
    at("/");
    expect(await screen.findByText("專題進度會議")).toBeTruthy();
    expect(screen.getByText("轉寫中的會議")).toBeTruthy();
    expect(screen.getByText("摘要失敗的會議")).toBeTruthy();
  });

  it("三種狀態的結果頁", async () => {
    at("/meetings/demo-done");
    expect(await screen.findByRole("heading", { name: "決議事項" })).toBeTruthy();
    cleanup();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    at("/meetings/demo-transcribing");
    expect(await screen.findByText(/正在用 Gemini 轉寫/)).toBeTruthy();
    vi.useRealTimers();
    cleanup();
    at("/meetings/demo-failed");
    expect(await screen.findByRole("button", { name: "重試" })).toBeTruthy();
  });

  it("新增頁：貼上逐字稿送出後進入結果頁", async () => {
    at("/new");
    fireEvent.click(screen.getByRole("tab", { name: "貼上逐字稿" }));
    fireEvent.change(screen.getByLabelText("逐字稿內容"), { target: { value: "[00:01] 小明：你好\n[00:05] 小華：再見" } });
    fireEvent.click(screen.getByRole("button", { name: "送出" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "決議事項" })).toBeTruthy());   // 已到結果頁
    expect(screen.getByRole("tab", { selected: true }).textContent).toBe("摘要與待辦");
  });
});
