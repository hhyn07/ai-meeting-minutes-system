/** S0-B PR 1：槽位排序、覆蓋、when 過濾、錯誤隔離（規格書 §5.2 驗收、§10.2「前端 slots 測試」）。 */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Slot from "./components/Slot";
import type { Meeting } from "./api/types";
import { _restoreSlots, _snapshotSlots, getSlotItems, registerSlot } from "./slots";

let saved: ReturnType<typeof _snapshotSlots>;
beforeEach(() => {
  saved = _snapshotSlots();
});
afterEach(() => {
  _restoreSlots(saved);
  cleanup();
  vi.restoreAllMocks();
});

const meeting = { id: "m1", status: "done", audio_available: false } as Meeting;
const Text = (label: string) => () => <span>{label}</span>;

describe("排序", () => {
  it("依 order 由小到大，同 order 依 id", () => {
    registerSlot("nav.links", { id: "c", order: 200, to: "/c", label: "C" });
    registerSlot("nav.links", { id: "b", order: 100, to: "/b", label: "B" });
    registerSlot("nav.links", { id: "a", order: 200, to: "/a", label: "A" });
    expect(getSlotItems("nav.links").map((x) => x.id)).toEqual(["b", "a", "c"]);
  });

  it("登記順序不影響結果", () => {
    const items = [
      { id: "x", order: 3, to: "/", label: "x" },
      { id: "y", order: 1, to: "/", label: "y" },
      { id: "z", order: 2, to: "/", label: "z" },
    ];
    items.reverse().forEach((it) => registerSlot("nav.links", it));
    expect(getSlotItems("nav.links").map((x) => x.id)).toEqual(["y", "z", "x"]);
  });
});

describe("覆蓋（同 id 取 priority 高者）", () => {
  it("priority 較高者取代基線，位置跟著新項目的 order", () => {
    registerSlot("result.summary.sections", { id: "actions", order: 300, component: Text("基線待辦") });
    registerSlot("result.summary.sections", { id: "actions", order: 310, priority: 10, component: Text("可編輯待辦") });
    const items = getSlotItems("result.summary.sections", { meeting });
    expect(items).toHaveLength(1);
    expect(items[0].order).toBe(310);
    render(<Slot name="result.summary.sections" props={{ meeting }} />);
    expect(screen.getByText("可編輯待辦")).toBeTruthy();
    expect(screen.queryByText("基線待辦")).toBeNull();
  });

  it("較低 priority 晚登記也不會蓋掉較高者", () => {
    registerSlot("result.banner", { id: "b", order: 1, priority: 5, component: Text("高") });
    registerSlot("result.banner", { id: "b", order: 1, priority: 1, component: Text("低") });
    render(<Slot name="result.banner" props={{ meeting }} />);
    expect(screen.getByText("高")).toBeTruthy();
  });

  it("同 id 同 priority 在開發模式（測試環境）丟例外", () => {
    registerSlot("result.banner", { id: "dup", order: 1, component: Text("1") });
    expect(() => registerSlot("result.banner", { id: "dup", order: 2, component: Text("2") })).toThrow(/相同 priority/);
  });

  it("同一個物件重複登記不算衝突（熱更新）", () => {
    const item = { id: "same", order: 1, component: Text("一次") };
    registerSlot("result.banner", item);
    registerSlot("result.banner", item);
    expect(getSlotItems("result.banner", { meeting })).toHaveLength(1);
  });

  it("不同槽位的同名 id 互不影響", () => {
    registerSlot("result.banner", { id: "x", order: 1, component: Text("banner") });
    registerSlot("result.topbar", { id: "x", order: 1, component: Text("topbar") });
    expect(getSlotItems("result.banner", { meeting })).toHaveLength(1);
    expect(getSlotItems("result.topbar", { meeting })).toHaveLength(1);
  });
});

describe("when 過濾", () => {
  it("when 回傳 false 不顯示；when 出錯也不顯示且不影響其他項目", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    registerSlot("result.topbar", { id: "player", order: 1, when: ({ meeting: m }) => m.audio_available, component: Text("播放器") });
    registerSlot("result.topbar", { id: "boom", order: 2, when: () => { throw new Error("x"); }, component: Text("壞掉") });
    registerSlot("result.topbar", { id: "ok", order: 3, component: Text("正常") });
    render(<Slot name="result.topbar" props={{ meeting }} />);
    expect(screen.queryByText("播放器")).toBeNull();
    expect(screen.queryByText("壞掉")).toBeNull();
    expect(screen.getByText("正常")).toBeTruthy();
    cleanup();
    render(<Slot name="result.topbar" props={{ meeting: { ...meeting, audio_available: true } }} />);
    expect(screen.getByText("播放器")).toBeTruthy();
  });
});

describe("錯誤隔離", () => {
  it("某個元件渲染時丟例外，只有它消失，其他照常顯示", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const Broken = () => { throw new Error("壞掉的模組"); };
    registerSlot("result.banner", { id: "a", order: 1, component: Text("前") });
    registerSlot("result.banner", { id: "broken", order: 2, component: Broken });
    registerSlot("result.banner", { id: "c", order: 3, component: Text("後") });
    render(<Slot name="result.banner" props={{ meeting }} />);
    expect(screen.getByText("前")).toBeTruthy();
    expect(screen.getByText("後")).toBeTruthy();
  });

  it("元件收到 Slot 的 props", () => {
    registerSlot("result.banner", { id: "t", order: 1, component: ({ meeting: m }) => <span>會議 {m.id}</span> });
    render(<Slot name="result.banner" props={{ meeting }} />);
    expect(screen.getByText("會議 m1")).toBeTruthy();
  });
});

describe("覆蓋＋when（審查修正）", () => {
  it("覆蓋項目這次不顯示時，退回基線項目", () => {
    registerSlot("result.transcript.row", { id: "row", order: 100, component: () => <li>基線列</li> });
    registerSlot("result.transcript.row", { id: "row", order: 100, priority: 10,
      when: ({ meeting: m }) => m.status === "done", component: () => <li>編輯列</li> });
    const seg = { idx: 0, start_sec: 0, end_sec: 1, speaker: null, text: "x" };
    render(<Slot name="result.transcript.row" props={{ meeting: { ...meeting, status: "transcribing" }, segment: seg }} />);
    expect(screen.getByText("基線列")).toBeTruthy();
    cleanup();
    render(<Slot name="result.transcript.row" props={{ meeting, segment: seg }} />);
    expect(screen.getByText("編輯列")).toBeTruthy();
    expect(screen.queryByText("基線列")).toBeNull();
  });
});
