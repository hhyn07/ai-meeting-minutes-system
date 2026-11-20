/**
 * Mock 層入口（S0-B PR 3）。main.tsx 只在 VITE_MOCK=1 時動態載入本檔，所以正式建置不會用到它。
 *
 * installMock()：
 * 1. 登記基線的假端點（mock/baseline.ts）
 * 2. 載入各模組的 src/modules/<模組>/mock.ts（底線開頭的資料夾不載入；載入失敗只略過）
 * 3. 取代 window.fetch：/api/* 由處理器回應（模擬 150ms 延遲），其他網址照常送出
 */
import { registerBaselineMocks } from "./baseline";
import { findMock, MockError, type MockResult } from "./registry";

export { registerMock, MockError } from "./registry";
export type { MockHandler, MockRequest } from "./registry";

const MODULE_MOCKS = import.meta.glob<unknown>(["../modules/*/mock.ts", "!../modules/_*/**"]);

const json = (status: number, data: unknown) =>
  new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

function toResponse(r: MockResult): Response {
  if (r instanceof Response) return r;
  if (Array.isArray(r) && r.length === 2 && typeof r[0] === "number") return json(r[0], r[1]);
  return json(200, r);
}

async function readBody(init?: RequestInit): Promise<unknown> {
  const b = init?.body;
  if (b === undefined || b === null) return undefined;
  if (typeof b === "string") {
    try {
      return JSON.parse(b);
    } catch {
      return b;
    }
  }
  return b;
}

/** 處理一個 /api/* 請求（不含延遲；測試直接呼叫）。 */
export async function handleMock(url: string, init?: RequestInit): Promise<Response> {
  const u = new URL(url, "http://mock.local");
  const method = (init?.method ?? "GET").toUpperCase();
  const hit = findMock(method, u.pathname);
  if (!hit) return json(404, { error: { code: "NOT_FOUND", message: `Mock 沒有處理 ${method} ${u.pathname}` } });
  try {
    const result = await hit.handler({ method, path: u.pathname, params: hit.params, query: u.searchParams, body: await readBody(init) });
    return toResponse(result);
  } catch (e) {
    if (e instanceof MockError) return json(e.status, { error: { code: e.code, message: e.message } });
    console.error("Mock 處理器發生錯誤", e);
    return json(500, { error: { code: "MOCK_ERROR", message: "Mock 處理器發生錯誤" } });
  }
}

export interface InstallOptions { delayMs?: number; showBadge?: boolean }

export async function installMock({ delayMs = 150, showBadge = true }: InstallOptions = {}): Promise<string[]> {
  registerBaselineMocks();
  const loaded: string[] = [];
  for (const path of Object.keys(MODULE_MOCKS).sort()) {
    const name = path.split("/")[2];
    try {
      await MODULE_MOCKS[path]();
      loaded.push(name);
    } catch (e) {
      console.error(`前端模組 ${name} 的 mock.ts 載入失敗，已略過`, e);
    }
  }
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const path = new URL(url, window.location.origin).pathname;
    if (!path.startsWith("/api/")) return realFetch(input, init);
    if (delayMs > 0) await new Promise((r) => setTimeout(r, delayMs));
    return handleMock(url, init);
  };
  if (showBadge) {
    const badge = document.createElement("div");
    badge.textContent = "Mock 資料（VITE_MOCK=1，沒有連後端）";
    badge.setAttribute("role", "note");
    badge.style.cssText = "position:fixed;bottom:8px;right:8px;z-index:50;padding:4px 10px;border-radius:9999px;"
      + "background:#fef3c7;color:#92400e;font-size:12px;box-shadow:0 1px 3px rgba(0,0,0,.15)";
    document.body.appendChild(badge);
  }
  console.info(`Mock 模式：已攔截 /api/*${loaded.length ? `；模組 mock：${loaded.join("、")}` : ""}`);
  return loaded;
}
