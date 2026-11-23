/**
 * M04 前端：可編輯的摘要、重點、待辦、決議（規格書 §5.6 驗收 1～4；K4 鎖定、K5 來源、K8 readOnly／插入點）。
 *
 * 以 Mock 層當後端（行為比照真後端，見 mock.ts），渲染真實的 ResultPage。
 * 同樣的情境另有真瀏覽器 E2E 驗證過（docs/modules/M04/README.md「驗證證據」）；這裡用 fireEvent，
 * 選擇器刻意與那批一致（角色＋名稱）。
 */
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { registerBaseline } from "../../baseline";
import { handleMock } from "../../mock";
import { _resetMocks } from "../../mock/registry";
import { registerBaselineMocks, resetMockData } from "../../mock/baseline";
import ResultPage from "../../result/ResultPage";
import { _restoreSlots, _snapshotSlots, registerSlot } from "../../slots";
import { registerEditingMock } from "./mock";
// 模組入口只會執行一次（匯入有快取），所以在檔案載入時就登記（同 open-questions 的測試）
import "./index";

let saved: ReturnType<typeof _snapshotSlots>;
let confirmAnswer = true;

const open = (readOnly = false) =>
  render(
    <MemoryRouter initialEntries={["/meetings/demo-done"]}>
      <Routes><Route path="/meetings/:id" element={<ResultPage readOnly={readOnly} />} /></Routes>
    </MemoryRouter>,
  );

/** 以 Mock 當後端；override 可讓特定請求失敗（例：PATCH 回 500）。 */
function serve(override?: (method: string, url: string) => Response | null) {
  vi.stubGlobal("fetch", vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    const u = String(url);
    return override?.((init?.method ?? "GET").toUpperCase(), u) ?? handleMock(u, init);
  }));
}
const serverError = (message: string, status = 500) =>
  new Response(JSON.stringify({ error: { code: "INTERNAL", message } }), { status, headers: { "Content-Type": "application/json" } });

const rowOf = (text: string) => screen.getByText(text).closest("tr") as HTMLElement;

beforeEach(() => {
  saved = _snapshotSlots();
  registerBaseline();
  _resetMocks();
  registerBaselineMocks();
  registerEditingMock();
  resetMockData();
  confirmAnswer = true;
  vi.spyOn(window, "confirm").mockImplementation(() => confirmAnswer);
  serve();
});
afterEach(() => {
  cleanup();
  _restoreSlots(saved);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("入口與覆蓋基線", () => {
  it("done 會議的四個區塊都有編輯控制項", async () => {
    open();
    expect(await screen.findByRole("button", { name: "編輯概要" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "編輯重點 1" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "編輯待辦：補齊測試資料" })).toBeTruthy();
    expect(screen.getByRole("button", { name: /^編輯決議：/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: "新增待辦" })).toBeTruthy();
  });
});

describe("概要", () => {
  it("編輯後顯示新內容與鎖頭；Esc 取消不變", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "編輯概要" }));
    fireEvent.change(screen.getByLabelText("概要"), { target: { value: "被取消的內容" } });
    fireEvent.keyDown(screen.getByLabelText("概要"), { key: "Escape" });
    expect(screen.queryByText(/被取消的內容/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "編輯概要" }));
    fireEvent.change(screen.getByLabelText("概要"), { target: { value: "人工改過的概要" } });
    fireEvent.click(screen.getByRole("button", { name: "儲存" }));
    const overview = await screen.findByTestId("overview");
    await waitFor(() => expect(within(overview).getByTestId("lock-badge")).toBeTruthy());
    expect(overview.textContent).toContain("人工改過的概要");
  });

  it("空白與超過 2000 字在欄位旁顯示 role=alert，不送出", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "編輯概要" }));
    fireEvent.change(screen.getByLabelText("概要"), { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: "儲存" }));
    expect(screen.getByRole("alert").textContent).toContain("不可空白");
    fireEvent.change(screen.getByLabelText("概要"), { target: { value: "好".repeat(2001) } });
    fireEvent.click(screen.getByRole("button", { name: "儲存" }));
    expect(screen.getByRole("alert").textContent).toContain("2000");
  });
});

describe("重點", () => {
  it("編輯後顯示；新增到 7 項後新增停用；只剩 1 項時刪除停用", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "編輯重點 1" }));
    fireEvent.change(screen.getByLabelText("重點 1"), { target: { value: "改過的重點" } });
    fireEvent.click(screen.getByRole("button", { name: "儲存" }));
    expect(await screen.findByText("改過的重點")).toBeTruthy();

    for (let i = 0; i < 5; i++) {
      fireEvent.click(screen.getByRole("button", { name: "新增重點" }));
      fireEvent.change(screen.getByLabelText("新增重點"), { target: { value: `新重點${i}` } });
      fireEvent.click(screen.getByRole("button", { name: "新增" }));
      await screen.findByText(`新重點${i}`);
    }
    await waitFor(() => expect((screen.getByRole("button", { name: "新增重點" }) as HTMLButtonElement).disabled).toBe(true));

    for (let i = 0; i < 6; i++) {
      const del = screen.getByRole("button", { name: "刪除重點 1" });
      await waitFor(() => expect((del as HTMLButtonElement).disabled).toBe(false));
      fireEvent.click(del);
      await waitFor(() => expect(screen.queryAllByRole("button", { name: /^刪除重點/ }).length).toBe(6 - i));
    }
    expect((screen.getByRole("button", { name: "刪除重點 1" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("待辦（驗收 1：鎖定規則）", () => {
  it("只勾選不鎖定；改內容鎖定；手動新增顯示「手動新增」與鎖頭", async () => {
    open();
    fireEvent.click(await screen.findByRole("checkbox", { name: "標記完成：補齊測試資料" }));
    await waitFor(() => expect((screen.getByRole("checkbox", { name: "標記完成：補齊測試資料" }) as HTMLInputElement).checked).toBe(true));
    expect(within(rowOf("補齊測試資料")).queryByTestId("lock-badge")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "編輯待辦：確認部署方式" }));
    fireEvent.change(screen.getByLabelText("事項"), { target: { value: "確認部署方式（改）" } });
    fireEvent.change(screen.getByLabelText("負責人"), { target: { value: "小華" } });
    fireEvent.click(screen.getByRole("button", { name: "儲存" }));
    await screen.findByText("確認部署方式（改）");
    await waitFor(() => expect(within(rowOf("確認部署方式（改）")).getByTestId("lock-badge")).toBeTruthy());
    expect(rowOf("確認部署方式（改）").textContent).toContain("小華");

    fireEvent.click(screen.getByRole("button", { name: "新增待辦" }));
    fireEvent.change(screen.getByLabelText("事項"), { target: { value: "手動待辦" } });
    fireEvent.click(screen.getByRole("button", { name: "新增" }));
    await screen.findByText("手動待辦");
    await waitFor(() => expect(within(rowOf("手動待辦")).getByTestId("manual-label")).toBeTruthy());
    expect(within(rowOf("手動待辦")).getByTestId("lock-badge")).toBeTruthy();
    expect(rowOf("手動待辦").textContent).toContain("未指定");
  });

  it("事項空白：role=alert，表單保持開啟；Esc 關閉", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "新增待辦" }));
    fireEvent.click(screen.getByRole("button", { name: "新增" }));
    expect(screen.getByRole("alert").textContent).toContain("事項不可空白");
    fireEvent.keyDown(screen.getByLabelText("事項"), { key: "Escape" });
    expect(screen.queryByLabelText("事項")).toBeNull();
  });

  it("刪除前確認：取消則保留，同意則移除", async () => {
    open();
    confirmAnswer = false;
    fireEvent.click(await screen.findByRole("button", { name: "刪除待辦：補齊測試資料" }));
    expect(screen.getByText("補齊測試資料")).toBeTruthy();
    confirmAnswer = true;
    fireEvent.click(screen.getByRole("button", { name: "刪除待辦：補齊測試資料" }));
    await waitFor(() => expect(screen.queryByText("補齊測試資料")).toBeNull());
  });

  it("HTML 內容以純文字顯示，不產生元素", async () => {
    open();
    const evil = '<img src=x onerror="window.__xss=1">';
    fireEvent.click(await screen.findByRole("button", { name: "新增待辦" }));
    fireEvent.change(screen.getByLabelText("事項"), { target: { value: evil } });
    fireEvent.click(screen.getByRole("button", { name: "新增" }));
    expect(await screen.findByText(evil)).toBeTruthy();
    expect(document.querySelector("tbody img")).toBeNull();
  });
});

describe("決議", () => {
  it("改內容鎖定；手動新增與刪除", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: /^編輯決議：/ }));
    fireEvent.change(screen.getByLabelText(/^決議：/), { target: { value: "改過的決議" } });
    fireEvent.click(screen.getByRole("button", { name: "儲存" }));
    expect(await screen.findByText(/改過的決議/)).toBeTruthy();
    await waitFor(() => expect(document.querySelector('[data-testid^="decision-"] [data-testid="lock-badge"]')).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "新增決議" }));
    fireEvent.change(screen.getByLabelText("新增決議"), { target: { value: "手動決議" } });
    fireEvent.click(screen.getByRole("button", { name: "新增" }));
    expect(await screen.findByText(/手動決議/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "刪除決議：手動決議" }));
    await waitFor(() => expect(screen.queryByText(/手動決議/)).toBeNull());
  });
});

describe("失敗還原（樂觀更新）", () => {
  it("勾選失敗：還原並在區塊內顯示伺服器訊息", async () => {
    serve((method) => (method === "PATCH" ? serverError("伺服器忙碌") : null));
    open();
    fireEvent.click(await screen.findByRole("checkbox", { name: "標記完成：補齊測試資料" }));
    await screen.findByText("伺服器忙碌");
    expect((screen.getByRole("checkbox", { name: "標記完成：補齊測試資料" }) as HTMLInputElement).checked).toBe(false);
  });

  it("刪除失敗：項目回到原本的位置", async () => {
    serve((method) => (method === "DELETE" ? serverError("會議處理中，無法編輯", 409) : null));
    open();
    fireEvent.click(await screen.findByRole("button", { name: "刪除待辦：補齊測試資料" }));
    await screen.findByText("會議處理中，無法編輯");
    const rows = Array.from(document.querySelectorAll("tbody tr")).map((r) => r.textContent ?? "");
    expect(rows[0]).toContain("補齊測試資料");
    expect(rows[1]).toContain("確認部署方式");
  });

  it("新增失敗：不留下樂觀新增的列，草稿保留", async () => {
    serve((method, url) => (method === "POST" && url.endsWith("/action-items") ? serverError("暫時失敗") : null));
    open();
    fireEvent.click(await screen.findByRole("button", { name: "新增待辦" }));
    fireEvent.change(screen.getByLabelText("事項"), { target: { value: "會失敗的新增" } });
    fireEvent.click(screen.getByRole("button", { name: "新增" }));
    await screen.findByText("暫時失敗");
    expect(document.querySelector("tbody")?.textContent).not.toContain("會失敗的新增");
    expect((screen.getByLabelText("事項") as HTMLInputElement).value).toBe("會失敗的新增");
  });
});

describe("readOnly（K8）與插入點", () => {
  it("readOnly：所有編輯控制項停用並顯示原因", async () => {
    open(true);
    await screen.findByRole("heading", { name: "決議事項" });
    expect(screen.getAllByRole("note").some((n) => n.textContent?.includes("唯讀"))).toBe(true);
    for (const name of ["編輯概要", "新增待辦", "新增重點", "新增決議", "編輯待辦：補齊測試資料", "刪除待辦：補齊測試資料"]) {
      expect((screen.getByRole("button", { name }) as HTMLButtonElement).disabled).toBe(true);
    }
    expect((screen.getByRole("checkbox", { name: "標記完成：補齊測試資料" }) as HTMLInputElement).disabled).toBe(true);
  });

  it("result.item.extraFields：每個既有項目渲染一次（2 待辦＋1 決議）", async () => {
    registerSlot("result.item.extraFields", {
      id: "test", order: 100,
      component: ({ kind }: { kind: "action" | "decision" }) => <span data-testid="extra" data-kind={kind} />,
    });
    open();
    await screen.findByRole("heading", { name: "決議事項" });
    expect(screen.getAllByTestId("extra").map((e) => e.getAttribute("data-kind")).join()).toBe("action,action,decision");
  });
});
