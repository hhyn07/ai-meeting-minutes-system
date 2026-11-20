/**
 * 零修改擴充驗收（規格書 §5.2 驗收 1）。只在 `npm run test:zero-mod` 時執行：
 * 該指令先把 modules/_example 複製成 modules/example（只「新增」一個資料夾），再跑這個測試，
 * 最後確認沒有任何既有檔案被修改。平常的 `npm test` 會略過這個檔案。
 *
 * 這裡走的是正式流程：loadModules()、installMock() 都用預設的 import.meta.glob，沒有手動匯入範例模組。
 */
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import App from "./App";
import { registerBaseline } from "./baseline";
import { installMock } from "./mock";
import { loadModules } from "./modules";

// 前端專案沒有裝 Node 的型別，用 globalThis 讀環境變數（測試在 Node 上執行）
const env = (globalThis as unknown as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};
const enabled = env.ZERO_MOD === "1";

describe.skipIf(!enabled)("零修改擴充：只新增 modules/example/", () => {
  let loaded: string[] = [];
  let mocks: string[] = [];
  beforeAll(async () => {
    registerBaseline();
    mocks = await installMock({ delayMs: 0, showBadge: false });
    loaded = await loadModules();
  });
  afterEach(() => cleanup());

  const at = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);

  it("自動載入了 example 的 index.ts 與 mock.ts", () => {
    expect(loaded).toContain("example");
    expect(mocks).toContain("example");
  });

  it("導覽列多一個連結（插在兩個基線連結之間）", () => {
    at("/");
    const labels = [...screen.getByRole("navigation").querySelectorAll("a")].map((a) => a.textContent ?? "");
    // 只檢查相對位置：其他模組也加連結時不需要修改這個測試
    expect(labels.indexOf("會議列表")).toBeLessThan(labels.indexOf("範例"));
    expect(labels.indexOf("範例")).toBeLessThan(labels.indexOf("新增會議"));
  });

  it("列表頁：完成的會議顯示範例徽章", async () => {
    at("/");
    expect(await screen.findByText("專題進度會議")).toBeTruthy();
    expect(screen.getAllByText("範例徽章").length).toBeGreaterThan(0);
  });

  it("結果頁：顯示範例橫幅（拿得到 ResultContext）", async () => {
    at("/meetings/demo-done");
    expect(await screen.findByText(/範例模組橫幅：這場會議有 4 句逐字稿/)).toBeTruthy();
  });

  it("可以進入模組自己的路由，資料來自模組自己的假端點", async () => {
    at("/example");
    expect(screen.getByRole("heading", { name: "範例模組頁面" })).toBeTruthy();
    expect(await screen.findByText("來自範例模組的假資料")).toBeTruthy();
  });
});
