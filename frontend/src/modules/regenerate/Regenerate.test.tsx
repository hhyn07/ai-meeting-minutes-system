/**
 * M05 前端：重新產生按鈕、確認對話框、三種橫幅（規格書 §5.7 驗收 1 到 6 的畫面部分；K7、K8）。
 *
 * 以 Mock 層當後端（行為比照真後端，見 mock.ts），渲染真實的 ResultPage。**不載入 M04**（editing）：
 * M05 對 M04 只有軟依賴，所以這裡看到的是基線的唯讀區塊；鎖定與保留的資料行為在 regenerate.mock.test.ts 與後端測試。
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { registerBaseline } from "../../baseline";
import { handleMock } from "../../mock";
import { liveMockMeeting, registerBaselineMocks, resetMockData } from "../../mock/baseline";
import { _resetMocks } from "../../mock/registry";
import ResultPage, { POLL_MS } from "../../result/ResultPage";
import { _restoreSlots, _snapshotSlots } from "../../slots";
import { FAIL_MARK, finishMockRegeneration, MOCK_FAILURE_MESSAGE, MOCK_NEW_TASK, registerRegenerateMock } from "./mock";
// 模組入口只會執行一次（匯入有快取），所以在檔案載入時就登記（同 editing 的測試）
import "./index";

let saved: ReturnType<typeof _snapshotSlots>;
let calls: Array<{ method: string; url: string; body: unknown }>;

const open = (readOnly = false, id = "demo-done") =>
  render(
    <MemoryRouter initialEntries={[`/meetings/${id}`]}>
      <Routes><Route path="/meetings/:id" element={<ResultPage readOnly={readOnly} />} /></Routes>
    </MemoryRouter>,
  );

/** 以 Mock 當後端；override 可讓特定請求回傳指定的 Response（例：POST 回 409）。 */
function serve(override?: (method: string, url: string) => Response | null) {
  vi.stubGlobal("fetch", vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const u = String(url);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ method, url: u, body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined });
    return override?.(method, u) ?? handleMock(u, init);
  }));
}
const live = () => liveMockMeeting("demo-done")!;
const posts = () => calls.filter((c) => c.method === "POST" && c.url.endsWith("/regenerate"));
/** 渲染結果頁（先改好 Mock 資料再呼叫）、聚焦「重新產生」按鈕並點開對話框。 */
const openDialog = async (readOnly = false) => {
  open(readOnly);
  const btn = await screen.findByRole("button", { name: "重新產生" });
  btn.focus();
  fireEvent.click(btn);
  return { btn, dialog: await screen.findByRole("dialog") };
};

beforeEach(() => {
  saved = _snapshotSlots();
  registerBaseline();
  _resetMocks();
  registerBaselineMocks();
  registerRegenerateMock({ autoFinishMs: null });     // 手動完成，測試才確定
  resetMockData();
  calls = [];
  serve();
});
afterEach(() => {
  cleanup();
  _restoreSlots(saved);
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("入口", () => {
  it("done 的會議有「重新產生」按鈕；處理中（轉寫中）沒有；唯讀（K8）沒有", async () => {
    open();
    expect(await screen.findByRole("button", { name: "重新產生" })).toBeTruthy();
    cleanup();
    open(false, "demo-transcribing");
    await screen.findByText(/正在用 Gemini 轉寫/);
    expect(screen.queryByRole("button", { name: /重新產生/ })).toBeNull();
    cleanup();
    open(true);
    await screen.findByText(/確認期末專題進度/);
    expect(screen.queryByRole("button", { name: /重新產生/ })).toBeNull();
  });

  it("重新生成中打開頁面：按鈕停用並說明原因、顯示進度橫幅、既有內容仍在（O-4）", async () => {
    live().status = "summarizing";
    open();
    const btn = await screen.findByRole("button", { name: "重新產生中…" });
    expect(btn.hasAttribute("disabled")).toBe(true);
    expect(btn.getAttribute("title")).toBe("處理中無法重新產生");
    expect((await screen.findByRole("status")).textContent).toContain("重新產生中");
    expect(screen.getByText(/確認期末專題進度/)).toBeTruthy();         // 摘要
    expect(screen.getByText("補齊測試資料")).toBeTruthy();             // 待辦
    expect(screen.getByRole("tab", { selected: true }).textContent).toBe("摘要與待辦");
  });
});

describe("確認對話框", () => {
  it("說明會保留什麼；沒有人工摘要時不提供「一併重寫」", async () => {
    const { dialog } = await openDialog();
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(dialog.textContent).toContain("你修改過的待辦與決議");
    expect(dialog.textContent).toContain("手動新增");
    expect(dialog.textContent).toContain("已勾選完成的待辦");
    expect(within(dialog).queryByRole("checkbox")).toBeNull();          // 只查對話框內：背後的頁面有待辦的「標記完成」checkbox
    expect(document.activeElement).toBe(dialog);                        // 焦點移進對話框
  });

  it("Esc 與「取消」都不送出請求；關閉後焦點回到原按鈕", async () => {
    const { btn, dialog } = await openDialog();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(btn);
    fireEvent.click(btn);
    fireEvent.click(await screen.findByRole("button", { name: "取消" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(posts()).toHaveLength(0);
  });

  it("Tab 在對話框內循環，不會跑到背後的頁面", async () => {
    const { dialog } = await openDialog();
    const confirm = screen.getByRole("button", { name: "開始重新產生" });
    confirm.focus();
    fireEvent.keyDown(confirm, { key: "Tab" });                         // 最後一個 → 回到第一個
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "取消" }));
    fireEvent.keyDown(dialog, { key: "Tab", shiftKey: true });          // 容器本身 + Shift+Tab → 最後一個
    expect(document.activeElement).toBe(confirm);
  });

  it("沒有人工摘要：送出 rewrite_summary=false", async () => {
    await openDialog();
    fireEvent.click(screen.getByRole("button", { name: "開始重新產生" }));
    await waitFor(() => expect(posts()).toHaveLength(1));
    expect(posts()[0].url).toBe("/api/meetings/demo-done/regenerate");
    expect(posts()[0].body).toEqual({ rewrite_summary: false });
  });

  it("有人工摘要：顯示「一併重寫」（預設不勾，附警告）；勾選後送出 rewrite_summary=true", async () => {
    Object.assign(live().summary!, { edited_by_user: true });
    const { dialog } = await openDialog();
    const box = within(dialog).getByRole("checkbox", { name: /一併重寫摘要與重點/ }) as HTMLInputElement;
    expect(box.checked).toBe(false);
    expect(dialog.textContent).toContain("會被新的內容覆蓋");
    fireEvent.click(box);
    fireEvent.click(screen.getByRole("button", { name: "開始重新產生" }));
    await waitFor(() => expect(posts()).toHaveLength(1));
    expect(posts()[0].body).toEqual({ rewrite_summary: true });
  });

  it("人工摘要但沒勾選：送出 rewrite_summary=false（預設保留人工版本）", async () => {
    Object.assign(live().summary!, { edited_by_user: true });
    await openDialog();
    fireEvent.click(screen.getByRole("button", { name: "開始重新產生" }));
    await waitFor(() => expect(posts()).toHaveLength(1));
    expect(posts()[0].body).toEqual({ rewrite_summary: false });
  });

  it("伺服器拒絕（409）：對話框關閉，頁面顯示 role=alert 的原因", async () => {
    serve((method, url) => method === "POST" && url.endsWith("/regenerate")
      ? new Response(JSON.stringify({ error: { code: "INVALID_STATE", message: "會議處理中，無法重新產生" } }), { status: 409 })
      : null);
    await openDialog();
    fireEvent.click(screen.getByRole("button", { name: "開始重新產生" }));
    expect((await screen.findByRole("alert")).textContent).toContain("會議處理中，無法重新產生");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("金鑰未設定時提示會失敗但原內容不會變動", async () => {
    serve((_method, url) => url === "/api/health"
      ? new Response(JSON.stringify({ llm_configured: false, fake_llm: false })) : null);
    const { dialog } = await openDialog();
    await waitFor(() => expect(dialog.textContent).toContain("GEMINI_API_KEY"));
    expect(dialog.textContent).toContain("原內容不會變動");
  });
});

describe("流程", () => {
  it("送出後：進度橫幅、既有內容唯讀仍在、按鈕停用；完成後自動更新並出現新項目", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await openDialog();
    fireEvent.click(screen.getByRole("button", { name: "開始重新產生" }));
    expect((await screen.findByRole("status")).textContent).toContain("重新產生中");
    expect(screen.getByText(/確認期末專題進度/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "重新產生中…" }).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("button", { name: "編輯資料" }).hasAttribute("disabled")).toBe(true);

    finishMockRegeneration("demo-done");
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 200); });
    expect(await screen.findByText(MOCK_NEW_TASK)).toBeTruthy();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByRole("button", { name: "重新產生" }).hasAttribute("disabled")).toBe(false);
  });

  it("失敗：橫幅說明原因與「原內容未變動」，內容仍在，可「再試一次」（K7）", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    live().title = `專題進度會議 ${FAIL_MARK}`;
    await openDialog();
    fireEvent.click(screen.getByRole("button", { name: "開始重新產生" }));
    await screen.findByRole("status");
    finishMockRegeneration("demo-done");
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS + 200); });
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("重新產生失敗，原內容未變動");
    expect(alert.textContent).toContain(MOCK_FAILURE_MESSAGE);
    expect(screen.getByText(/確認期末專題進度/)).toBeTruthy();
    expect(screen.queryByText(MOCK_NEW_TASK)).toBeNull();               // 沒有新增任何東西
    fireEvent.click(screen.getByRole("button", { name: "再試一次" }));
    expect(await screen.findByRole("dialog")).toBeTruthy();
  });

  it("失敗橫幅在唯讀（K8）時只顯示原因，沒有按鈕", async () => {
    live().error_message = MOCK_FAILURE_MESSAGE;
    open(true);
    expect((await screen.findByRole("alert")).textContent).toContain(MOCK_FAILURE_MESSAGE);
    expect(screen.queryByRole("button", { name: "再試一次" })).toBeNull();
  });
});

describe("摘要可能過時", () => {
  it("summary_stale 為 true 時顯示提示與重新產生入口；沒有就不顯示", async () => {
    open();
    await screen.findByText(/確認期末專題進度/);
    expect(screen.queryByText(/可能已過時/)).toBeNull();
    cleanup();
    Object.assign(live(), { summary_stale: true, generated_at: "2026-11-24T10:00:00+00:00" });
    open();
    expect(await screen.findByText(/可能已過時/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "依最新逐字稿重新產生" }));
    expect(await screen.findByRole("dialog")).toBeTruthy();
  });

  it("唯讀時只顯示提示，沒有按鈕", async () => {
    Object.assign(live(), { summary_stale: true });
    open(true);
    expect(await screen.findByText(/可能已過時/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "依最新逐字稿重新產生" })).toBeNull();
  });
});
