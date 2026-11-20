/** S0-B PR 1：模組自動載入與錯誤隔離；基線登記。 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BASELINE_NAV, BASELINE_ROUTES, registerBaseline } from "./baseline";
import { loadModules } from "./modules";
import { _restoreSlots, _snapshotSlots, getSlotItems, registerSlot } from "./slots";

let saved: ReturnType<typeof _snapshotSlots>;
beforeEach(() => {
  saved = _snapshotSlots();
});
afterEach(() => {
  _restoreSlots(saved);
  vi.restoreAllMocks();
});

describe("loadModules", () => {
  it("依路徑排序逐一載入；某個模組載入失敗只略過它", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const order: string[] = [];
    const loaded = await loadModules({
      "./modules/zeta/index.ts": async () => { order.push("zeta"); },
      "./modules/alpha/index.ts": async () => {
        order.push("alpha");
        registerSlot("nav.links", { id: "alpha", order: 150, to: "/alpha", label: "Alpha" });
      },
      "./modules/broken/index.ts": async () => { order.push("broken"); throw new Error("壞掉"); },
    });
    expect(order).toEqual(["alpha", "broken", "zeta"]);
    expect(loaded).toEqual(["alpha", "zeta"]);
    expect(getSlotItems("nav.links").map((x) => x.id)).toContain("alpha");
  });

  it("底線開頭的資料夾（_example）不會被載入", async () => {
    // 不寫死「目前有哪些模組」：其他模組加進來時不需要修改這個測試（規格書 §3.1）
    const loaded = await loadModules();
    expect(loaded.some((n) => n.startsWith("_"))).toBe(false);
    expect(loaded).toEqual([...loaded].sort());
  });
});

describe("基線登記", () => {
  it("導覽列與路由和 v0.3 相同，重複呼叫不會重複登記", () => {
    registerBaseline();
    registerBaseline();
    expect(getSlotItems("nav.links").map((x) => [x.to, x.label])).toEqual(BASELINE_NAV.map((x) => [x.to, x.label]));
    expect(getSlotItems("nav.links").map((x) => x.label)).toEqual(["會議列表", "新增會議"]);
    expect(getSlotItems("routes").map((x) => x.path)).toEqual(["/", "/new", "/meetings/:id"]);
    expect(getSlotItems("routes")).toHaveLength(BASELINE_ROUTES.length);
  });

  it("模組可以插在兩個基線連結之間", () => {
    registerBaseline();
    registerSlot("nav.links", { id: "search", order: 150, to: "/search", label: "搜尋" });
    expect(getSlotItems("nav.links").map((x) => x.label)).toEqual(["會議列表", "搜尋", "新增會議"]);
  });
});
