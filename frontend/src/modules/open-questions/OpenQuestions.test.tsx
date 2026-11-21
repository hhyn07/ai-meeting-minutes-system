/** M02 前端：待確認事項區塊（規格書 §5.4：order 250、為空時不顯示、舊會議照常顯示）與 Mock 擴充。 */
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Meeting } from "../../api/types";
import { registerBaseline } from "../../baseline";
import { handleMock } from "../../mock";
import { registerBaselineMocks, resetMockData } from "../../mock/baseline";
import { doneMeeting } from "../../mock/fixtures";
import { _resetMocks } from "../../mock/registry";
import ResultPage from "../../result/ResultPage";
import { _restoreSlots, _snapshotSlots, getSlotItems } from "../../slots";
import OpenQuestionsSection, { hasOpenQuestions, openQuestionsOf } from "./OpenQuestionsSection";
import { MOCK_OPEN_QUESTIONS, registerOpenQuestionsMock } from "./mock";
// 模組入口只會執行一次（匯入有快取），所以在檔案載入時就登記（同 M01 Banner.test.tsx 的作法）
import "./index";

let saved: ReturnType<typeof _snapshotSlots>;

const withQuestions = (open_questions: unknown, over: Partial<Meeting> = {}): Meeting =>
  ({ ...doneMeeting, ...over, summary: { ...doneMeeting.summary!, open_questions } as Meeting["summary"] });

const QUESTIONS = [
  { text: "學校範本是否有指定的版本？", source_idx: 3, source_sec: 20 },
  { text: "部署方式尚未決定", source_idx: null, source_sec: null },
];

function serve(meetings: Meeting[]) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/health") return new Response(JSON.stringify({ llm_configured: true, fake_llm: false }));
    const m = meetings.find((x) => url === `/api/meetings/${x.id}`);
    return m
      ? new Response(JSON.stringify(m))
      : new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "找不到這場會議" } }), { status: 404 });
  }));
}

const open = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/meetings/:id" element={<ResultPage readOnly={false} />} /></Routes>
    </MemoryRouter>,
  );
const headings = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);

beforeEach(() => {
  saved = _snapshotSlots();
  registerBaseline();
});
afterEach(() => {
  _restoreSlots(saved);
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("openQuestionsOf／hasOpenQuestions", () => {
  it("欄位缺漏（舊會議）、空陣列、不是陣列、沒有 summary → 沒有可顯示的項目", () => {
    expect(openQuestionsOf(doneMeeting)).toEqual([]);
    expect(openQuestionsOf(withQuestions([]))).toEqual([]);
    expect(openQuestionsOf(withQuestions("壞資料"))).toEqual([]);
    expect(openQuestionsOf({ summary: null })).toEqual([]);
    expect(hasOpenQuestions(doneMeeting)).toBe(false);
    expect(hasOpenQuestions(withQuestions([]))).toBe(false);
  });

  it("略過沒有文字的項目；有項目且 done 才顯示", () => {
    const m = withQuestions([{ text: "  ", source_idx: 1, source_sec: 5 }, null, ...QUESTIONS]);
    expect(openQuestionsOf(m)).toEqual(QUESTIONS);
    expect(hasOpenQuestions(m)).toBe(true);
    expect(hasOpenQuestions({ ...m, status: "summarizing" })).toBe(false);
  });
});

describe("槽位登記", () => {
  it("openQuestions 登記在 result.summary.sections，order 250（重點 200 與待辦 300 之間）", () => {
    const item = getSlotItems("result.summary.sections", { meeting: withQuestions(QUESTIONS) }).find((x) => x.id === "openQuestions");
    expect(item?.order).toBe(250);
    const ids = getSlotItems("result.summary.sections", { meeting: withQuestions(QUESTIONS) }).map((x) => x.id);
    expect(ids).toEqual(["overview", "keyPoints", "openQuestions", "actions", "decisions"]);
  });

  it("沒有待確認事項時 when 為 false，槽位不含此區塊", () => {
    const ids = getSlotItems("result.summary.sections", { meeting: doneMeeting }).map((x) => x.id);
    expect(ids).toEqual(["overview", "keyPoints", "actions", "decisions"]);
  });
});

describe("結果頁", () => {
  it("有待確認事項：區塊插在重點與待辦之間，顯示文字與來源標籤", async () => {
    serve([withQuestions(QUESTIONS)]);
    open("/meetings/demo-done");
    await screen.findByText("學校範本是否有指定的版本？");
    expect(headings()).toEqual(["摘要", "重點", "待確認事項", "待辦事項", "決議事項"]);
    // 決議事項也引用同一句（00:20），所以只在待確認事項區塊內查詢
    const list = within(screen.getByTestId("open-questions"));
    expect(list.getByRole("button", { name: "00:20" })).toBeTruthy();           // 有來源：可跳轉的時間標籤
    expect(list.getByText("來源未確認")).toBeTruthy();                           // 沒有來源：K5
  });

  it("點來源標籤會切到逐字稿分頁", async () => {
    serve([withQuestions(QUESTIONS)]);
    open("/meetings/demo-done");
    await screen.findByText("學校範本是否有指定的版本？");
    const list = screen.getByTestId("open-questions");
    fireEvent.click(list.querySelector("button")!);
    expect(screen.getByRole("tab", { selected: true }).textContent).toContain("逐字稿");
  });

  it("舊會議（沒有欄位）與空陣列：不出現待確認區塊，其餘照常", async () => {
    serve([doneMeeting, withQuestions([], { id: "empty" })]);
    open("/meetings/demo-done");
    await screen.findByText(doneMeeting.summary!.overview);
    expect(headings()).toEqual(["摘要", "重點", "待辦事項", "決議事項"]);
    expect(screen.queryByTestId("open-questions")).toBeNull();
    cleanup();
    open("/meetings/empty");
    await screen.findByText(doneMeeting.summary!.overview);
    expect(headings()).toEqual(["摘要", "重點", "待辦事項", "決議事項"]);
  });

  it("沒有時間戳記的會議：來源以 #編號 呈現", async () => {
    serve([withQuestions([{ text: "問題", source_idx: 3, source_sec: 0 }], { has_timestamps: false })]);
    open("/meetings/demo-done");
    await screen.findByText("問題");
    // 決議事項也引用同一句（#4），所以只在待確認事項區塊內查詢
    expect(within(screen.getByTestId("open-questions")).getByRole("button", { name: "#4" })).toBeTruthy();
  });

  it("內容以純文字顯示，不會被當成 HTML", async () => {
    serve([withQuestions([{ text: "<img src=x onerror=alert(1)>要確認", source_idx: null, source_sec: null }])]);
    open("/meetings/demo-done");
    const li = await screen.findByText(/要確認/);
    expect(li.textContent).toContain("<img src=x onerror=alert(1)>");
    expect(document.querySelector("img")).toBeNull();
  });
});

describe("元件單獨渲染需要 ResultContext", () => {
  it("不在結果頁裡使用會丟出明確的錯誤（被槽位的錯誤邊界接住，不拖垮整頁）", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<OpenQuestionsSection />)).toThrow("useResult()");
  });
});

describe("Mock 擴充", () => {
  beforeEach(() => {
    _resetMocks();
    registerBaselineMocks();
    registerOpenQuestionsMock();
  });
  afterEach(() => resetMockData());

  it("demo-done 帶有待確認事項（形狀符合 K6）；轉寫中、失敗與舊形狀的長會議沒有", async () => {
    const done = await (await handleMock("/api/meetings/demo-done")).json();
    expect(done.summary.open_questions).toEqual(MOCK_OPEN_QUESTIONS);
    expect(done.summary.key_points[0]).toEqual(doneMeeting.summary!.key_points[0]);   // 其他欄位不變
    const failed = await (await handleMock("/api/meetings/demo-failed")).json();
    expect(failed.summary).toBeUndefined();
    const long = await (await handleMock("/api/meetings/demo-long")).json();
    expect(long.summary.open_questions).toBeUndefined();
  });

  it("找不到會議時仍回統一的 404 錯誤；重複登記不會重複包裝", async () => {
    registerOpenQuestionsMock();
    const r = await handleMock("/api/meetings/nope");
    expect(r.status).toBe(404);
    const done = await (await handleMock("/api/meetings/demo-done")).json();
    expect(done.summary.open_questions).toHaveLength(MOCK_OPEN_QUESTIONS.length);
  });
});
