/**
 * 共用的 HTTP 呼叫（規格書 v1.1 §3.3）：request()、ApiError、addInterceptor()。
 *
 * 錯誤一律轉成 ApiError（後端統一格式 {"error": {"code", "message"}}，K10）。
 * addInterceptor() 讓模組在「回應不成功」時做事（例如 M17 在 401 時導向登入頁），不必修改本檔。
 */

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

/** 回應不成功時呼叫（在丟出 ApiError 之前）。不得丟例外；丟了也只記錄，不影響原本的錯誤。 */
export type Interceptor = (error: ApiError, request: { url: string; method: string }) => void;

const interceptors: Interceptor[] = [];

/** 登記攔截器，回傳取消登記的函式。 */
export function addInterceptor(fn: Interceptor): () => void {
  interceptors.push(fn);
  return () => {
    const i = interceptors.indexOf(fn);
    if (i >= 0) interceptors.splice(i, 1);
  };
}

function notify(error: ApiError, url: string, method: string) {
  for (const fn of [...interceptors]) {
    try {
      fn(error, { url, method });
    } catch (e) {
      console.error("API 攔截器發生錯誤，已略過", e);
    }
  }
}

export async function request<T>(input: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  let res: Response;
  try {
    res = await fetch(input, init);
  } catch {
    const err = new ApiError("NETWORK", "無法連線到伺服器，請確認服務是否已啟動", 0);
    notify(err, input, method);
    throw err;
  }
  if (!res.ok) {
    let code = "UNKNOWN";
    let message = `請求失敗（HTTP ${res.status}）`;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
      }
    } catch {
      /* 非 JSON 回應（例如 nginx 的 413）沿用預設訊息 */
      if (res.status === 413) {
        code = "FILE_TOO_LARGE";
        message = "檔案過大，超過上傳上限";
      }
    }
    const err = new ApiError(code, message, res.status);
    notify(err, input, method);
    throw err;
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const enc = encodeURIComponent;

export const jsonBody = (method: string, body: unknown): RequestInit => ({
  method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});
