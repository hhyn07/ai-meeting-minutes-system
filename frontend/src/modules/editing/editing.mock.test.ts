/** M04 mock.ts：Mock 模式的假端點行為比照後端（狀態碼、驗證、鎖定、K5、持久化）。 */
import { beforeEach, describe, expect, it } from "vitest";
import { getMeeting, request } from "../../api";
import { jsonBody } from "../../api/http";
import { resetMockData, registerBaselineMocks } from "../../mock/baseline";
import { _resetMocks, findMock, registerMock } from "../../mock/registry";
import type { Meeting } from "../../api/types";
import { registerEditingMock } from "./mock";
import * as api from "./api";

beforeEach(() => {
  _resetMocks();
  registerBaselineMocks();
  registerEditingMock();
  resetMockData();
  window.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const { handleMock } = await import("../../mock");
    return handleMock(typeof input === "string" ? input : String(input), init);
  }) as typeof fetch;
});

/** 記憶體中「活的」會議物件（getMeeting 經 fetch 回來的是 JSON 複本，改它不會影響資料）。 */
const live = (id: string): Meeting => {
  const path = `/api/meetings/${id}`;
  const hit = findMock("GET", path)!;
  return hit.handler({ method: "GET", path, params: hit.params, query: new URLSearchParams(), body: undefined }) as Meeting;
};
const fail = (p: Promise<unknown>, status: number, code: string) => expect(p).rejects.toMatchObject({ status, code });

describe("待辦（驗收 1）", () => {
  it("改內容 → 鎖定；只勾選 → 不鎖定；手動新增 → manual", async () => {
    const toggled = await api.patchAction("demo-done", 1, { is_done: true });
    expect(toggled).toMatchObject({ is_done: true, edited_by_user: false });
    const edited = await api.patchAction("demo-done", 2, { task: "改過的待辦" });
    expect(edited).toMatchObject({ task: "改過的待辦", edited_by_user: true });
    const created = await api.createAction("demo-done", { task: "手動新增", owner: "小華", due: null });
    expect(created).toMatchObject({ origin: "manual", source_idx: null, source_sec: null, is_new: false, owner: "小華" });
    expect(created.id).toBeGreaterThan(1000);
  });
  it("值沒變不鎖定；空白負責人 → 未指定", async () => {
    expect((await api.patchAction("demo-done", 1, { task: "補齊測試資料" })).edited_by_user).toBe(false);
    expect((await api.createAction("demo-done", { task: "t", owner: "  ", due: null })).owner).toBe("未指定");
  });
  it("is_new 於編輯後清除、只確認不鎖定", async () => {
    Object.assign(live("demo-done").action_items![0], { is_new: true });      // M05 才會設定；直接寫入模擬
    expect(await api.patchAction("demo-done", 1, { is_new: false })).toMatchObject({ is_new: false, edited_by_user: false });
  });
  it("刪除回 204，之後 GET 看不到；再刪 404", async () => {
    await api.deleteAction("demo-done", 1);
    expect((await getMeeting("demo-done")).action_items!.map((a) => a.id)).toEqual([2]);
    await fail(api.deleteAction("demo-done", 1), 404, "NOT_FOUND");
  });
  it("編輯在重新讀取後仍在（驗收 4）", async () => {
    await api.patchAction("demo-done", 2, { task: "持久化", owner: "小華" });
    expect((await getMeeting("demo-done")).action_items![1]).toMatchObject({ task: "持久化", owner: "小華", edited_by_user: true });
  });
});

describe("狀態與錯誤碼（驗收 2）", () => {
  it("處理中與非 done 一律 409；找不到 404", async () => {
    for (const id of ["demo-transcribing", "demo-failed"]) {
      await fail(api.patchSummary(id, { overview: "x" }), 409, "INVALID_STATE");
      await fail(api.createAction(id, { task: "x", owner: "x", due: null }), 409, "INVALID_STATE");
      await fail(api.patchAction(id, 1, { is_done: true }), 409, "INVALID_STATE");
      await fail(api.deleteDecision(id, 1), 409, "INVALID_STATE");
    }
    await fail(api.createDecision("nope", { content: "x" }), 404, "NOT_FOUND");
    await fail(api.patchAction("demo-done", 999, { is_done: true }), 404, "NOT_FOUND");
  });
  it.each([
    ["PATCH", "/api/meetings/demo-done/action-items/1", {}],
    ["PATCH", "/api/meetings/demo-done/action-items/1", { is_done: "yes" }],
    ["PATCH", "/api/meetings/demo-done/action-items/1", { is_new: true }],
    ["PATCH", "/api/meetings/demo-done/action-items/1", { origin: "manual" }],
    ["PATCH", "/api/meetings/demo-done/action-items/1", { due_date: "2026-02-xx" }],
    ["POST", "/api/meetings/demo-done/action-items", { task: "" }],
    ["POST", "/api/meetings/demo-done/action-items", { task: "t", origin: "ai" }],
    ["POST", "/api/meetings/demo-done/decisions", { content: "好".repeat(501) }],
    ["PATCH", "/api/meetings/demo-done/decisions/1", { is_done: true }],
    ["PATCH", "/api/meetings/demo-done/summary", {}],
    ["PATCH", "/api/meetings/demo-done/summary", { key_points: [] }],
  ])("%s %s %j → 422", async (method, path, body) => {
    await fail(request(path, jsonBody(method, body)), 422, "VALIDATION_ERROR");
  });
});

describe("決議與摘要", () => {
  it("決議：改內容鎖定、手動新增 manual、刪除", async () => {
    expect(await api.patchDecision("demo-done", 1, { content: "改決議" })).toMatchObject({ content: "改決議", edited_by_user: true });
    const d = await api.createDecision("demo-done", { content: "手動決議" });
    expect(d).toMatchObject({ origin: "manual", source_idx: null });
    await api.deleteDecision("demo-done", d.id);
    expect((await getMeeting("demo-done")).decisions).toHaveLength(1);
  });
  it("摘要：改概要鎖定；重點整份取代，source_sec 由伺服器依句子回填（K5）", async () => {
    const s = await api.patchSummary("demo-done", { overview: "人工概要", key_points: [{ text: "新一", source_idx: 2 }, { text: "新二", source_idx: null }] });
    expect(s.edited_by_user).toBe(true);
    expect(s.key_points).toEqual([{ text: "新一", source_idx: 2, source_sec: 12 }, { text: "新二", source_idx: null, source_sec: null }]);
    expect((await getMeeting("demo-done")).summary).toMatchObject({ overview: "人工概要", edited_by_user: true });
  });
  it("重點來源不存在 → 422 且不寫入", async () => {
    await fail(api.patchSummary("demo-done", { overview: "不該寫入", key_points: [{ text: "a", source_idx: 99 }] }), 422, "VALIDATION_ERROR");
    expect((await getMeeting("demo-done")).summary!.overview).not.toBe("不該寫入");
  });
  it("沒有差異不鎖定", async () => {
    const m = await getMeeting("demo-done");
    expect((await api.patchSummary("demo-done", { overview: m.summary!.overview })).edited_by_user).toBe(false);
  });
});

describe("與其他模組的 Mock 共存（E2E 抓到的缺陷：GET 被包裝成回傳複本）", () => {
  it("GET /api/meetings/:id 被其他模組包裝並回傳 summary 複本時，編輯仍會持久", async () => {
    // 模擬 M02 open-questions 的作法：包裝 GET，每次回傳新的 summary 物件
    const base = findMock("GET", "/api/meetings/_")!.handler;
    registerMock("GET", "/api/meetings/:id", async (req) => {
      const m = (await base(req)) as Meeting;
      return { ...m, summary: m.summary && { ...m.summary, open_questions: [] } };
    });
    await api.patchSummary("demo-done", { overview: "經包裝後仍要持久" });
    await api.patchSummary("demo-done", { key_points: [{ text: "新重點", source_idx: 1 }] });
    expect((await getMeeting("demo-done")).summary).toMatchObject({
      overview: "經包裝後仍要持久", edited_by_user: true, key_points: [{ text: "新重點", source_idx: 1, source_sec: 5 }] });
  });
  it("沒有基線 Mock 時不註冊任何端點（不會誤蓋別人的）", () => {
    _resetMocks();
    registerEditingMock();
    expect(findMock("PATCH", "/api/meetings/x/summary")).toBeNull();
  });
});
