/**
 * M06 前端：列表空狀態與新增頁的「載入示範會議」、徽章、結果頁橫幅（規格書 §5.8）。
 *
 * 列表與新增頁用真實元件＋假的 fetch；結果頁用 Mock 層當後端（同 Regenerate.test.tsx）。
 * 按鈕只在後端 DEMO_MODE=true 時出現（GET /api/demo）；問失敗視為沒開。
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { registerBaseline } from "../../baseline";
import type { MeetingListItem } from "../../api/types";
import { handleMock } from "../../mock";
import { fixtureMeetings, toListItem } from "../../mock/fixtures";
import { registerBaselineMocks, resetMockData } from "../../mock/baseline";
import { _resetMocks } from "../../mock/registry";
import MeetingList from "../../pages/MeetingList";
import NewMeeting from "../../pages/NewMeeting";
import ResultPage from "../../result/ResultPage";
import { _restoreSlots, _snapshotSlots, getSlotItems } from "../../slots";
import { _resetDemoStatus } from "./useDemo";
import { _setMockDemoEnabled, registerDemoMock } from "./mock";
// 模組入口只會執行一次（匯入有快取），所以在檔案載入時就登記
import "./index";

let saved: ReturnType<typeof _snapshotSlots>;
let calls: Array<{ method: string; url: string }>;
let items: MeetingListItem[];
let status: "on" | "off" | "error";
let postDemo: () => Promise<Response>;

const json = (data: unknown, code = 200) => new Response(JSON.stringify(data), { status: code });
const ok = () => json({ id: "demo-1", status: "done" }, 201);
const posts = (url: string) => calls.filter((c) => c.method === "POST" && c.url === url);

beforeEach(() => {
  saved = _snapshotSlots();
  _resetDemoStatus();
  calls = [];
  items = [];
  status = "on";
  postDemo = async () => ok();
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ method, url });
    if (url === "/api/demo" && method === "GET") return status === "error" ? json({}, 500) : json({ enabled: status === "on" });
    if (url === "/api/demo" && method === "POST") return postDemo();
    if (url === "/api/health") return json({ llm_configured: false });
    if (url.startsWith("/api/meetings?")) return json({ items, total: items.length });
    return json({}, 404);
  }));
});
afterEach(() => {
  _restoreSlots(saved);
  cleanup();
  vi.unstubAllGlobals();
});

function Landing() {
  const { id } = useParams();
  return <p>結果頁：{id}</p>;
}

const app = (page: JSX.Element, path = "/") =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={path} element={page} />
        <Route path="/meetings/:id" element={<Landing />} />
      </Routes>
    </MemoryRouter>,
  );

const demoCalled = () => waitFor(() => expect(calls.some((c) => c.method === "GET" && c.url === "/api/demo")).toBe(true));

describe("列表空狀態（list.empty）", () => {
  it("DEMO_MODE 開啟且列表是空的：出現「載入示範會議」；按下去載入並跳到新會議", async () => {
    app(<MeetingList />);
    expect(await screen.findByText("還沒有任何會議")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: "載入示範會議" }));
    expect(await screen.findByText("結果頁：demo-1")).toBeTruthy();
    expect(posts("/api/demo")).toHaveLength(1);
  });

  it("DEMO_MODE 沒開：不顯示；問失敗也不顯示（寧可沒有按鈕，也不要按了會失敗的按鈕）", async () => {
    status = "off";
    app(<MeetingList />);
    await screen.findByText("還沒有任何會議");
    await demoCalled();
    expect(screen.queryByRole("button", { name: "載入示範會議" })).toBeNull();
    cleanup();
    _resetDemoStatus();
    status = "error";
    app(<MeetingList />);
    await screen.findByText("還沒有任何會議");
    await waitFor(() => expect(calls.filter((c) => c.url === "/api/demo").length).toBeGreaterThan(1));
    expect(screen.queryByRole("button", { name: "載入示範會議" })).toBeNull();
  });

  it("問失敗不會被快取：後端恢復後，下次顯示就有按鈕", async () => {
    status = "error";
    app(<MeetingList />);
    await screen.findByText("還沒有任何會議");
    await demoCalled();
    cleanup();
    status = "on";
    app(<MeetingList />);
    expect(await screen.findByRole("button", { name: "載入示範會議" })).toBeTruthy();
  });

  it("列表有會議時不顯示（那不是空狀態）", async () => {
    items = fixtureMeetings.map(toListItem);
    app(<MeetingList />);
    await screen.findByText("專題進度會議");
    expect(screen.queryByRole("button", { name: "載入示範會議" })).toBeNull();
  });

  it("套用篩選後沒有結果：不顯示（「沒有符合條件」不是「還沒有任何會議」）", async () => {
    app(<MeetingList />);
    expect(await screen.findByRole("button", { name: "載入示範會議" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/狀態/), { target: { value: "done" } });
    expect(await screen.findByText("沒有符合條件的會議")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "載入示範會議" })).toBeNull();
  });

  it("載入中停用（防連點：每點一次就多一場會議），只送出一次請求", async () => {
    let release: (r: Response) => void = () => {};
    postDemo = () => new Promise<Response>((res) => { release = res; });
    app(<MeetingList />);
    const btn = await screen.findByRole("button", { name: "載入示範會議" });
    fireEvent.click(btn);
    const busy = await screen.findByRole("button", { name: "載入中…" });
    expect(busy.hasAttribute("disabled")).toBe(true);
    fireEvent.click(busy);
    expect(posts("/api/demo")).toHaveLength(1);
    release(ok());
    expect(await screen.findByText("結果頁：demo-1")).toBeTruthy();
  });

  it("載入失敗：顯示原因（role=alert），按鈕恢復可再試", async () => {
    postDemo = async () => json({ error: { code: "DEMO_UNAVAILABLE", message: "示範資料無法載入，請確認 app/demo/demo_meeting.json 完整" } }, 500);
    app(<MeetingList />);
    fireEvent.click(await screen.findByRole("button", { name: "載入示範會議" }));
    expect((await screen.findByRole("alert")).textContent).toContain("示範資料無法載入");
    const again = screen.getByRole("button", { name: "載入示範會議" });
    expect(again.hasAttribute("disabled")).toBe(false);
    postDemo = async () => ok();
    fireEvent.click(again);
    expect(await screen.findByText("結果頁：demo-1")).toBeTruthy();
    expect(posts("/api/demo")).toHaveLength(2);
  });
});

describe("新增頁（new.options）", () => {
  it("在表單裡出現「載入示範會議」；按下去只載入示範，不會送出表單（沒有 POST /api/meetings）", async () => {
    app(<NewMeeting />, "/new");
    const btn = await screen.findByRole("button", { name: "載入示範會議" });
    expect(btn.getAttribute("type")).toBe("button");
    expect(btn.closest("form")).not.toBeNull();
    fireEvent.click(btn);
    expect(await screen.findByText("結果頁：demo-1")).toBeTruthy();
    expect(posts("/api/demo")).toHaveLength(1);
    expect(posts("/api/meetings")).toHaveLength(0);
  });

  it("DEMO_MODE 沒開：新增頁沒有按鈕，其餘照舊", async () => {
    status = "off";
    app(<NewMeeting />, "/new");
    await screen.findByText("新增會議記錄");
    await demoCalled();
    expect(screen.queryByRole("button", { name: "載入示範會議" })).toBeNull();
    expect(screen.getByRole("button", { name: "送出" })).toBeTruthy();
  });
});

describe("徽章與橫幅", () => {
  it("list.rowBadges：只有示範會議有「示範」徽章", async () => {
    items = [...fixtureMeetings.map(toListItem), { ...toListItem(fixtureMeetings[0]), id: "demo-real", title: "社團成果展籌備會（示範）", is_demo: true }];
    app(<MeetingList />);
    await screen.findByText("社團成果展籌備會（示範）");
    expect(screen.getAllByText("示範")).toHaveLength(1);
    expect(screen.getByTestId("demo-badge-demo-real")).toBeTruthy();
  });

  it("槽位 when：只有 is_demo 的會議才登記橫幅與徽章", () => {
    const base = { ...fixtureMeetings[0] };
    const ids = (m: typeof base) => getSlotItems("result.banner", { meeting: m }).map((i) => i.id);
    expect(ids({ ...base, is_demo: false })).not.toContain("demo");
    expect(ids({ ...base, is_demo: true })).toContain("demo");
    const li = (is_demo: boolean) => getSlotItems("list.rowBadges", { meeting: { ...toListItem(base), is_demo } }).map((i) => i.id);
    expect(li(false)).not.toContain("demo");
    expect(li(true)).toContain("demo");
    expect(getSlotItems("list.empty", { filtered: true }).map((i) => i.id)).not.toContain("demo");
    expect(getSlotItems("list.empty", { filtered: false }).map((i) => i.id)).toContain("demo");
  });
});

describe("結果頁（Mock 當後端）", () => {
  const open = (id: string) =>
    render(
      <MemoryRouter initialEntries={[`/meetings/${id}`]}>
        <Routes><Route path="/meetings/:id" element={<ResultPage />} /></Routes>
      </MemoryRouter>,
    );

  it("示範會議顯示說明橫幅（含音檔是合成音的說明）；一般會議沒有", async () => {
    registerBaseline();
    _resetMocks();
    registerBaselineMocks();
    registerDemoMock();
    resetMockData();
    _setMockDemoEnabled(true);
    vi.stubGlobal("fetch", vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => handleMock(String(url), init)));
    const created = await (await fetch("/api/demo", { method: "POST" })).json() as { id: string };
    open(created.id);
    const note = await screen.findByText(/這是示範會議/);
    expect(note.textContent).toContain("合成");
    expect((await screen.findAllByText(/成果展/)).length).toBeGreaterThan(0);      // 標題與內容都在畫面上
    expect(within(document.body).getAllByText(/待確認/).length).toBeGreaterThan(0);
    cleanup();
    open("demo-done");
    await screen.findByText(/確認期末專題進度/);
    expect(screen.queryByText(/這是示範會議/)).toBeNull();
  });
});
