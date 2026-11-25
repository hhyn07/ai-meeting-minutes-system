/** M05 mock.ts：Mock 模式的 /regenerate 行為比照後端（狀態碼、O-4、K4 保留、is_new、K7 失敗）。 */
import { beforeEach, describe, expect, it } from "vitest";
import { getMeeting } from "../../api";
import type { Meeting } from "../../api/types";
import { liveMockMeeting, registerBaselineMocks, resetMockData } from "../../mock/baseline";
import { _resetMocks } from "../../mock/registry";
import { regenerateMeeting } from "./api";
import {
  FAIL_MARK, finishMockRegeneration, MOCK_FAILURE_MESSAGE, MOCK_NEW_DECISION, MOCK_NEW_TASK, parseBody,
  registerRegenerateMock,
} from "./mock";

beforeEach(() => {
  _resetMocks();
  registerBaselineMocks();
  registerRegenerateMock({ autoFinishMs: null });     // 手動完成，測試才確定
  resetMockData();
  window.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const { handleMock } = await import("../../mock");
    return handleMock(typeof input === "string" ? input : String(input), init);
  }) as typeof fetch;
});

const live = (id = "demo-done"): Meeting => liveMockMeeting(id)!;
const fail = (p: Promise<unknown>, status: number, code: string) => expect(p).rejects.toMatchObject({ status, code });

describe("狀態與錯誤碼", () => {
  it("done：202 → summarizing；期間 GET 仍回傳既有結果（O-4）", async () => {
    expect(await regenerateMeeting("demo-done")).toEqual({ id: "demo-done", status: "summarizing" });
    const m = await getMeeting("demo-done");
    expect(m.status).toBe("summarizing");
    expect(m.summary?.overview).toContain("確認期末專題進度");
    expect(m.action_items).toHaveLength(2);
    expect(m.decisions).toHaveLength(1);
  });

  it("重複點擊第二次 409；處理中、transcribed、failed 但有摘要都 409；找不到 404", async () => {
    await regenerateMeeting("demo-done");
    await fail(regenerateMeeting("demo-done"), 409, "INVALID_STATE");
    await fail(regenerateMeeting("demo-transcribing"), 409, "INVALID_STATE");
    live("demo-failed").summary = { overview: "x", key_points: [] };
    await fail(regenerateMeeting("demo-failed"), 409, "INVALID_STATE");
    live("demo-long").status = "transcribed";
    await fail(regenerateMeeting("demo-long"), 409, "INVALID_STATE");
    await fail(regenerateMeeting("nope"), 404, "NOT_FOUND");
  });

  it("failed 且沒有摘要：等同重試（202 queued）", async () => {
    expect(await regenerateMeeting("demo-failed")).toEqual({ id: "demo-failed", status: "queued" });
    expect((await getMeeting("demo-failed")).status).toBe("done");
  });

  it("驗證順序 404 → 409 → 422：處理中的會議送壞 body 是 409；done 送壞 body 是 422 且狀態不變", async () => {
    const post = (id: string, body: unknown) =>
      fetch(`/api/meetings/${id}/regenerate`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    expect((await post("demo-transcribing", { x: 1 })).status).toBe(409);
    for (const body of [{ rewrite_summary: "yes" }, { x: 1 }, [1], "text"]) {
      const r = await post("demo-done", body);
      expect(r.status).toBe(422);
      expect((await r.json()).error.code).toBe("VALIDATION_ERROR");
    }
    expect(live().status).toBe("done");
  });

  it("parseBody：沒有 body、null、{} 是預設值", () => {
    expect([undefined, null, {}, { rewrite_summary: false }].map(parseBody)).toEqual([false, false, false, false]);
    expect(parseBody({ rewrite_summary: true })).toBe(true);
  });
});

describe("完成後的合併", () => {
  it("新項目標 is_new；既有的 AI 項目、已完成項、鎖定項、手動項都不變（K4）", async () => {
    const m = live();
    m.action_items![0].is_done = true;                                  // 已勾選完成
    Object.assign(m.action_items![1], { task: "人工改過的待辦", edited_by_user: true });
    m.decisions!.push({ id: 900, content: "手動新增的決議", source_idx: null, source_sec: null, origin: "manual" });
    await regenerateMeeting("demo-done");
    finishMockRegeneration("demo-done");
    const after = await getMeeting("demo-done");
    expect(after.status).toBe("done");
    expect(after.action_items!.find((a) => a.id === 1)).toMatchObject({ is_done: true, task: "補齊測試資料" });
    expect(after.action_items!.find((a) => a.id === 2)).toMatchObject({ task: "人工改過的待辦", edited_by_user: true });
    expect(after.action_items!.find((a) => a.task === MOCK_NEW_TASK)).toMatchObject({ is_new: true, origin: "ai", is_done: false });
    expect(after.decisions!.find((d) => d.content === "手動新增的決議")).toMatchObject({ origin: "manual" });
    expect(after.decisions!.find((d) => d.content === MOCK_NEW_DECISION)).toMatchObject({ is_new: true });
  });

  it("成功：generated_at 更新、summary_stale 清除、error_message 清除", async () => {
    Object.assign(live(), { error_message: "上次失敗", summary_stale: true });
    await regenerateMeeting("demo-done");
    finishMockRegeneration("demo-done");
    const m = await getMeeting("demo-done");
    expect(m.error_message).toBeNull();
    expect(m.summary_stale).toBe(false);
    expect(Number.isNaN(Date.parse(m.generated_at ?? ""))).toBe(false);
  });

  it("再次重新產生不會重複新增同一個項目", async () => {
    for (let i = 0; i < 2; i++) {
      await regenerateMeeting("demo-done");
      finishMockRegeneration("demo-done");
    }
    const m = await getMeeting("demo-done");
    expect(m.action_items!.filter((a) => a.task === MOCK_NEW_TASK)).toHaveLength(1);
    expect(m.decisions!.filter((d) => d.content === MOCK_NEW_DECISION)).toHaveLength(1);
  });

  it("沒有人工版本：概要與重點被取代；有人工版本：預設保留，rewrite_summary 才覆蓋並清除旗標", async () => {
    await regenerateMeeting("demo-done");
    finishMockRegeneration("demo-done");
    expect((await getMeeting("demo-done")).summary?.overview).toContain("（重新產生）");

    Object.assign(live().summary!, { overview: "人工改過的概要", edited_by_user: true });
    await regenerateMeeting("demo-done");
    finishMockRegeneration("demo-done");
    expect((await getMeeting("demo-done")).summary).toMatchObject({ overview: "人工改過的概要", edited_by_user: true });

    await regenerateMeeting("demo-done", true);
    finishMockRegeneration("demo-done");
    const s = (await getMeeting("demo-done")).summary!;
    expect(s.overview).toContain("（重新產生）");
    expect(s.edited_by_user).toBe(false);
  });
});

describe("失敗（K7）", () => {
  it("資料完全不動、狀態回 done、error_message 寫原因；下次成功會清除", async () => {
    live().title = `專題進度會議 ${FAIL_MARK}`;
    const before = structuredClone({ ...live(), status: "done" as const });
    await regenerateMeeting("demo-done");
    finishMockRegeneration("demo-done");
    const m = await getMeeting("demo-done");
    expect(m.status).toBe("done");
    expect(m.error_message).toBe(MOCK_FAILURE_MESSAGE);
    expect({ ...m, error_message: null }).toEqual({ ...before, error_message: null });

    live().title = "專題進度會議";
    await regenerateMeeting("demo-done");
    finishMockRegeneration("demo-done");
    expect((await getMeeting("demo-done")).error_message).toBeNull();
  });
});
