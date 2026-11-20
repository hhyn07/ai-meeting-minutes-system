/** S0-B PR 1：App 改為從槽位讀導覽列與路由後，畫面與 v0.3 相同（冒煙測試，fetch 以假資料取代）。 */
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import { registerBaseline } from "./baseline";
import { _restoreSlots, _snapshotSlots, registerSlot } from "./slots";

let saved: ReturnType<typeof _snapshotSlots>;
beforeEach(() => {
  saved = _snapshotSlots();
  registerBaseline();
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.startsWith("/api/health")) return new Response(JSON.stringify({ llm_configured: true }));
    if (url.startsWith("/api/meetings?")) return new Response(JSON.stringify({ items: [], total: 0 }));
    return new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "找不到這場會議" } }), { status: 404 });
  }));
});
afterEach(() => {
  _restoreSlots(saved);
  cleanup();
  vi.unstubAllGlobals();
});

const at = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

it("導覽列有兩個基線連結", () => {
  at("/");
  const nav = screen.getByRole("navigation");
  expect([...nav.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")]))
    .toEqual([["會議列表", "/"], ["新增會議", "/new"]]);
});

it("三個基線路由與找不到頁面", async () => {
  at("/");
  expect(await screen.findByText("還沒有任何會議")).toBeTruthy();
  cleanup();
  at("/new");
  expect(screen.getByRole("heading", { name: "新增會議記錄" })).toBeTruthy();
  cleanup();
  at("/meetings/nope");
  expect(await screen.findByText("找不到這場會議")).toBeTruthy();
  cleanup();
  at("/no-such-page");
  expect(screen.getByText("找不到頁面")).toBeTruthy();
});

it("模組登記的連結與路由會出現（零修改擴充的最小版本）", () => {
  registerSlot("nav.links", { id: "demo", order: 150, to: "/demo", label: "示範" });
  registerSlot("routes", { id: "demo", order: 900, path: "/demo", component: () => <h1>示範頁</h1> });
  at("/demo");
  expect(screen.getByRole("heading", { name: "示範頁" })).toBeTruthy();
  expect([...screen.getByRole("navigation").querySelectorAll("a")].map((a) => a.textContent))
    .toEqual(["會議列表", "示範", "新增會議"]);
});
