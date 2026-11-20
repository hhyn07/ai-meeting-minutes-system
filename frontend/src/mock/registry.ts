/**
 * Mock 處理器登記處（規格書 v1.1 §3.3、§5.2）。VITE_MOCK=1 時，所有 /api/* 請求都由這裡的處理器回應，不連後端。
 *
 * 模組在 src/modules/<模組>/mock.ts 呼叫 registerMock() 加自己的端點（只在 Mock 模式載入，不會進正式流程）：
 *
 *   registerMock("GET", "/api/search", ({ query }) => ({ items: [], total: 0 }));
 *   registerMock("POST", "/api/meetings/:id/regenerate", ({ params }) => [202, { id: params.id, status: "summarizing" }]);
 *
 * 處理器回傳：資料物件（200）、[狀態碼, 資料]、或 Response。丟出 MockError 會回傳統一錯誤格式（K10）。
 * 後登記的處理器優先（模組可以覆蓋基線的假端點）。
 */

export interface MockRequest {
  method: string;
  path: string;
  params: Record<string, string>;
  query: URLSearchParams;
  /** JSON body 解析後的物件；FormData 原樣；沒有 body 為 undefined */
  body: unknown;
}

export type MockResult = unknown | [number, unknown] | Response;
export type MockHandler = (req: MockRequest) => MockResult | Promise<MockResult>;

export class MockError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

interface Entry { method: string; pattern: RegExp; keys: string[]; handler: MockHandler }

const entries: Entry[] = [];

function compile(path: string): { pattern: RegExp; keys: string[] } {
  const keys: string[] = [];
  const src = path.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\\?:(\w+)/g, (_, k: string) => {
    keys.push(k);
    return "([^/]+)";
  });
  return { pattern: new RegExp(`^${src}$`), keys };
}

export function registerMock(method: string, path: string, handler: MockHandler): void {
  entries.unshift({ method: method.toUpperCase(), ...compile(path), handler });
}

export function findMock(method: string, path: string): { handler: MockHandler; params: Record<string, string> } | null {
  for (const e of entries) {
    if (e.method !== method.toUpperCase()) continue;
    const m = e.pattern.exec(path);
    if (m) {
      const params: Record<string, string> = {};
      e.keys.forEach((k, i) => { params[k] = decodeURIComponent(m[i + 1]); });
      return { handler: e.handler, params };
    }
  }
  return null;
}

/** 測試用：清空登記。 */
export function _resetMocks(): void {
  entries.length = 0;
}
