/** S0-B PR 2：列表頁與新增頁的槽位（list.*、new.*）。fetch 以假資料取代。 */
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fixtureMeetings, toListItem } from "../mock/fixtures";
import { _restoreSlots, _snapshotSlots, registerSlot, type ListFilterProps, type NewMeetingProps } from "../slots";
import MeetingList from "./MeetingList";
import NewMeeting from "./NewMeeting";

let saved: ReturnType<typeof _snapshotSlots>;
let urls: string[];
let posted: FormData | null;
let listItems = fixtureMeetings.map(toListItem);

beforeEach(() => {
  saved = _snapshotSlots();
  urls = [];
  posted = null;
  listItems = fixtureMeetings.map(toListItem);
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    urls.push(url);
    if (url === "/api/health") return new Response(JSON.stringify({ llm_configured: true }));
    if (url === "/api/meetings" && init?.method === "POST") {
      posted = init.body as FormData;
      return new Response(JSON.stringify({ id: "new-id", status: "queued" }), { status: 201 });
    }
    if (url.startsWith("/api/meetings?")) return new Response(JSON.stringify({ items: listItems, total: listItems.length }));
    return new Response("{}", { status: 404 });
  }));
});
afterEach(() => {
  _restoreSlots(saved);
  cleanup();
  vi.unstubAllGlobals();
});

const at = (el: JSX.Element) => render(<MemoryRouter>{el}</MemoryRouter>);

describe("列表頁", () => {
  it("list.rowBadges 在每一列出現，拿得到該列的會議", async () => {
    registerSlot("list.rowBadges", { id: "demo", order: 1, when: ({ meeting }) => meeting.status === "done",
      component: ({ meeting }) => <span>徽章:{meeting.id}</span> });
    at(<MeetingList />);
    expect(await screen.findByText("徽章:demo-done")).toBeTruthy();
    expect(screen.queryByText("徽章:demo-failed")).toBeNull();
  });

  it("list.filters 設定的查詢參數會帶到 GET /api/meetings，清除後拿掉", async () => {
    const Filter = ({ query, setQuery }: ListFilterProps) => (
      <button type="button" onClick={() => setQuery("tag", query.tag ? null : "週會")}>標籤篩選</button>
    );
    registerSlot("list.filters", { id: "tag", order: 1, component: Filter });
    at(<MeetingList />);
    fireEvent.click(await screen.findByText("標籤篩選"));
    await waitFor(() => expect(urls.some((u) => u.includes("tag=%E9%80%B1%E6%9C%83"))).toBe(true));
    const n = urls.length;
    fireEvent.click(screen.getByText("標籤篩選"));
    await waitFor(() => expect(urls.length).toBeGreaterThan(n));
    expect(urls[urls.length - 1]).not.toContain("tag=");
  });

  it("list.empty 在空狀態出現（M06 的「載入示範會議」）", async () => {
    listItems = [];
    registerSlot("list.empty", { id: "demo", order: 1, component: ({ filtered }) => <button type="button">載入示範會議{filtered ? "?" : ""}</button> });
    at(<MeetingList />);
    expect(await screen.findByText("還沒有任何會議")).toBeTruthy();
    expect(screen.getByText("載入示範會議")).toBeTruthy();
  });

  it("沒有模組時查詢網址與 v0.3 相同", async () => {
    at(<MeetingList />);
    await screen.findByText("專題進度會議");
    expect(urls).toContain("/api/meetings?limit=20&offset=0");
  });
});

describe("新增頁", () => {
  it("new.options 的模組欄位會一起送出（M07 的 template）", async () => {
    const Template = ({ setExtra }: NewMeetingProps) => {
      useEffect(() => setExtra("template", "weekly"), [setExtra]);
      return <span>模板下拉</span>;
    };
    registerSlot("new.options", { id: "template", order: 1, component: Template });
    at(<NewMeeting />);
    expect(screen.getByText("模板下拉")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "貼上逐字稿" }));
    fireEvent.change(screen.getByLabelText("逐字稿內容"), { target: { value: "[00:01] 你好" } });
    fireEvent.click(screen.getByRole("button", { name: "送出" }));
    await waitFor(() => expect(posted).not.toBeNull());
    expect(posted!.get("template")).toBe("weekly");
    expect(posted!.get("transcript_text")).toBe("[00:01] 你好");
  });

  it("new.inputTabs 拿得到目前的輸入方式", () => {
    registerSlot("new.inputTabs", { id: "x", order: 1, component: ({ tab }) => <span>目前：{tab}</span> });
    at(<NewMeeting />);
    expect(screen.getByText("目前：upload")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "貼上逐字稿" }));
    expect(screen.getByText("目前：paste")).toBeTruthy();
  });
});
