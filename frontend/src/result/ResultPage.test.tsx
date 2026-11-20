/**
 * S0-B PR 2：結果頁拆分後的行為（§5.2 驗收 3 的自動化部分）、槽位擴充與覆蓋、深層連結、readOnly。
 * fetch 以 fixtures 取代（不需要後端）。
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Meeting } from "../api/types";
import { registerBaseline } from "../baseline";
import { doneMeeting, failedMeeting, transcribingMeeting } from "../mock/fixtures";
import { _restoreSlots, _snapshotSlots, registerSlot } from "../slots";
import { useResult } from "./ResultContext";
import ResultPage from "./ResultPage";
import Section from "./Section";

let saved: ReturnType<typeof _snapshotSlots>;
let health: Record<string, unknown>;
let calls: Array<[string, string]>;

function serve(meetings: Meeting[]) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push([method, url]);
    if (url === "/api/health") return new Response(JSON.stringify(health));
    const toggle = url.match(/^\/api\/meetings\/([^/]+)\/action-items\/(\d+)$/);
    if (toggle && method === "PATCH") {
      const m = meetings.find((x) => x.id === toggle[1])!;
      const item = m.action_items!.find((a) => a.id === Number(toggle[2]))!;
      return new Response(JSON.stringify({ ...item, ...JSON.parse(String(init!.body)) }));
    }
    const one = url.match(/^\/api\/meetings\/([^/?]+)$/);
    const m = one && meetings.find((x) => x.id === decodeURIComponent(one[1]));
    if (m) return new Response(JSON.stringify(m));
    return new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "找不到這場會議" } }), { status: 404 });
  }));
}

beforeEach(() => {
  saved = _snapshotSlots();
  registerBaseline();
  health = { llm_configured: true, fake_llm: false };
  calls = [];
  serve([doneMeeting, failedMeeting, transcribingMeeting]);
});
afterEach(() => {
  _restoreSlots(saved);
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const open = (path: string, readOnly = false) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/meetings/:id" element={<ResultPage readOnly={readOnly} />} />
        <Route path="/" element={<p>列表頁</p>} />
      </Routes>
    </MemoryRouter>,
  );

const headings = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
const selectedTab = () => screen.getByRole("tab", { selected: true }).textContent;

describe("已完成的會議", () => {
  it("預設看摘要分頁，四個基線區塊依序出現", async () => {
    open("/meetings/demo-done");
    expect(await screen.findByText(doneMeeting.summary!.overview)).toBeTruthy();
    expect(selectedTab()).toBe("摘要與待辦");
    expect(headings()).toEqual(["摘要", "重點", "待辦事項", "決議事項"]);
    expect(screen.getByText("匯出 Markdown").getAttribute("href")).toBe("/api/meetings/demo-done/export.md");
  });

  it("重點有來源時顯示來源標籤，沒有來源時不顯示「來源未確認」", async () => {
    open("/meetings/demo-done");
    const list = within((await screen.findByRole("heading", { name: "重點" })).closest("section")!);
    expect(list.getByRole("button", { name: "00:05" })).toBeTruthy();
    expect(list.queryByText("來源未確認")).toBeNull();
  });

  it("點待辦的來源：切到逐字稿分頁並標亮該句", async () => {
    open("/meetings/demo-done");
    fireEvent.click(await screen.findByRole("button", { name: "00:12" }));
    expect(selectedTab()).toContain("逐字稿");
    expect(document.getElementById("seg-2")!.className).toContain("bg-yellow-100");
  });

  it("勾選待辦：送出 PATCH，畫面換成伺服器回傳的狀態", async () => {
    open("/meetings/demo-done");
    const box = await screen.findByRole("checkbox", { name: "標記完成：補齊測試資料" });
    fireEvent.click(box);
    await waitFor(() => expect((box as HTMLInputElement).checked).toBe(true));
    expect(calls).toContainEqual(["PATCH", "/api/meetings/demo-done/action-items/1"]);
  });
});

describe("深層連結", () => {
  it("?seg=3 → 逐字稿分頁、第 3 句標亮", async () => {
    open("/meetings/demo-done?seg=3");
    await screen.findByText("簡報就統一用學校的範本。");
    expect(selectedTab()).toContain("逐字稿");
    expect(document.getElementById("seg-3")!.className).toContain("bg-yellow-100");
  });

  it("?tab=transcript 指定分頁；不合法的 seg 忽略", async () => {
    open("/meetings/demo-done?tab=transcript&seg=abc");
    await screen.findByText("今天確認期末專題的進度。");
    expect(selectedTab()).toContain("逐字稿");
    expect(document.querySelector(".bg-yellow-100")).toBeNull();
  });

  it("不合法的 seg（非數字）不會切換分頁", async () => {
    open("/meetings/demo-done?seg=abc");
    await screen.findByText(doneMeeting.summary!.overview);
    expect(selectedTab()).toBe("摘要與待辦");
  });
});

describe("其他狀態", () => {
  it("轉寫中：預設逐字稿分頁、顯示進度框、有目前的句子", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open("/meetings/demo-transcribing");
    expect(await screen.findByText(/正在用 Gemini 轉寫/)).toBeTruthy();
    expect(selectedTab()).toContain("逐字稿");
    expect(screen.getByText("前端畫面這週可以完成初版。")).toBeTruthy();
    expect(screen.getByRole("button", { name: "編輯資料" }).hasAttribute("disabled")).toBe(true);
    vi.useRealTimers();
  });

  it("失敗：顯示原因與重試；按重試送出 POST /retry", async () => {
    open("/meetings/demo-failed");
    expect(await screen.findByText(/HTTP 429/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "重試" }));
    await waitFor(() => expect(calls).toContainEqual(["POST", "/api/meetings/demo-failed/retry"]));
  });

  it("找不到會議", async () => {
    open("/meetings/nope");
    expect(await screen.findByText("找不到這場會議")).toBeTruthy();
  });

  it("FAKE_LLM 開啟時顯示開發模式提示", async () => {
    health = { llm_configured: false, fake_llm: true };
    open("/meetings/demo-failed");
    expect(await screen.findByText(/開發模式（FAKE_LLM）/)).toBeTruthy();
    expect(screen.queryByText(/尚未設定 GEMINI_API_KEY/)).toBeNull();
  });
});

describe("readOnly（M18 分享頁）", () => {
  it("沒有編輯、刪除、重試；勾選框停用", async () => {
    open("/meetings/demo-done", true);
    await screen.findByText(doneMeeting.summary!.overview);
    expect(screen.queryByRole("button", { name: "編輯資料" })).toBeNull();
    expect(screen.queryByRole("button", { name: "刪除會議" })).toBeNull();
    expect(screen.getByRole("checkbox", { name: "標記完成：補齊測試資料" }).hasAttribute("disabled")).toBe(true);
    cleanup();
    open("/meetings/demo-failed", true);
    await screen.findByText(/HTTP 429/);
    expect(screen.queryByRole("button", { name: "重試" })).toBeNull();
  });
});

describe("模組擴充（只登記、不改結果頁）", () => {
  it("新增區塊插在中間；同 id 較高 priority 取代基線區塊", async () => {
    registerSlot("result.summary.sections", { id: "openQuestions", order: 250,
      component: () => <Section title="待確認事項"><p>預算上限</p></Section> });
    registerSlot("result.summary.sections", { id: "actions", order: 300, priority: 10,
      component: () => <Section title="待辦事項（可編輯）"><p>編輯版</p></Section> });
    open("/meetings/demo-done");
    await screen.findByText("預算上限");
    expect(headings()).toEqual(["摘要", "重點", "待確認事項", "待辦事項（可編輯）", "決議事項"]);
  });

  it("模組元件用 useResult() 取得 context；topbar、banner、headerActions、exportMenu、toolbar 都會出現", async () => {
    const Probe = ({ where }: { where: string }) => {
      const { meeting, readOnly } = useResult();
      return <span>{where}:{meeting.id}:{String(readOnly)}</span>;
    };
    registerSlot("result.topbar", { id: "p", order: 1, component: () => <Probe where="topbar" /> });
    registerSlot("result.banner", { id: "p", order: 1, component: () => <Probe where="banner" /> });
    registerSlot("result.headerActions", { id: "p", order: 1, component: () => <Probe where="actions" /> });
    registerSlot("result.exportMenu", { id: "p", order: 1, component: () => <Probe where="export" /> });
    registerSlot("result.transcript.toolbar", { id: "p", order: 1, component: () => <Probe where="toolbar" /> });
    open("/meetings/demo-done?tab=transcript");
    for (const w of ["topbar", "banner", "actions", "export", "toolbar"]) {
      expect(await screen.findByText(`${w}:demo-done:false`)).toBeTruthy();
    }
  });

  it("jumpHandlers：模組的處理器在基線之後執行（M03 用來 seek）；處理器出錯不影響其他", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const seen: unknown[] = [];
    registerSlot("result.jumpHandlers", { id: "boom", order: 150, handle: () => { throw new Error("x"); } });
    registerSlot("result.jumpHandlers", { id: "player", order: 200, handle: (src, ctx) => seen.push([src.source_sec, ctx.tab]) });
    open("/meetings/demo-done");
    fireEvent.click(await screen.findByRole("button", { name: "00:20" }));
    expect(seen).toEqual([[20, "summary"]]);           // ctx 是點擊當下的值；基線已經要求切到逐字稿
    expect(selectedTab()).toContain("逐字稿");
  });

  it("逐字稿句列可被覆蓋（M08 的編輯列）", async () => {
    registerSlot("result.transcript.row", { id: "row", order: 100, priority: 10,
      component: ({ segment }) => <li>編輯列 #{segment.idx}</li> });
    open("/meetings/demo-done?tab=transcript");
    expect(await screen.findByText("編輯列 #0")).toBeTruthy();
    expect(screen.queryByText("今天確認期末專題的進度。")).toBeNull();
  });
});

describe("在結果頁之間切換（審查修正）", () => {
  it("切到另一場會議：重新讀取，不沿用上一場的編輯表單與標亮", async () => {
    const { ResultRoute } = await import("./ResultPage");
    const { useNavigate } = await import("react-router-dom");
    const Go = () => {
      const nav = useNavigate();
      return <button type="button" onClick={() => nav("/meetings/demo-failed?tab=transcript")}>去另一場</button>;
    };
    render(
      <MemoryRouter initialEntries={["/meetings/demo-done?seg=2"]}>
        <Go />
        <Routes><Route path="/meetings/:id" element={<ResultRoute />} /></Routes>
      </MemoryRouter>,
    );
    await screen.findByText("測試資料我下週五前補齊。");
    fireEvent.click(screen.getByRole("button", { name: "編輯資料" }));
    expect(screen.getByRole("button", { name: "儲存" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "去另一場" }));
    expect(await screen.findByRole("heading", { name: "摘要失敗的會議" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "儲存" })).toBeNull();     // 編輯表單沒有沿用
    expect(document.querySelector(".bg-yellow-100")).toBeNull();          // 上一場的 ?seg=2 標亮沒有沿用
  });
});
