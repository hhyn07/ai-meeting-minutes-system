/** S0-B PR 1：request()、ApiError、addInterceptor()（規格書 §3.3）。 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { addInterceptor, ApiError, request } from "./http";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const respond = (status: number, body: unknown, json = true) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(json ? JSON.stringify(body) : String(body), { status })));

describe("request", () => {
  it("成功時回傳 JSON；204 回傳 undefined", async () => {
    respond(200, { ok: 1 });
    expect(await request("/api/x")).toEqual({ ok: 1 });
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 204 })));
    expect(await request("/api/x", { method: "DELETE" })).toBeUndefined();
  });

  it("後端統一錯誤格式轉成 ApiError（K10）", async () => {
    respond(409, { error: { code: "INVALID_STATE", message: "會議處理中" } });
    await expect(request("/api/x")).rejects.toMatchObject({ code: "INVALID_STATE", status: 409, message: "會議處理中" });
  });

  it("非 JSON 的 413（nginx）給固定訊息；連不上給 NETWORK", async () => {
    respond(413, "<html>too large</html>", false);
    await expect(request("/api/x")).rejects.toMatchObject({ code: "FILE_TOO_LARGE", status: 413 });
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("failed"); }));
    await expect(request("/api/x")).rejects.toMatchObject({ code: "NETWORK", status: 0 });
  });
});

describe("addInterceptor", () => {
  it("失敗時在丟出錯誤前被呼叫，取得錯誤與請求資訊；成功時不呼叫", async () => {
    const seen: Array<[string, number, string, string]> = [];
    const off = addInterceptor((e, req) => seen.push([e.code, e.status, req.url, req.method]));
    respond(401, { error: { code: "UNAUTHORIZED", message: "請先登入" } });
    await expect(request("/api/me", { method: "post" })).rejects.toBeInstanceOf(ApiError);
    respond(200, {});
    await request("/api/ok");
    expect(seen).toEqual([["UNAUTHORIZED", 401, "/api/me", "POST"]]);
    off();
    respond(401, { error: { code: "UNAUTHORIZED", message: "x" } });
    await expect(request("/api/me")).rejects.toBeInstanceOf(ApiError);
    expect(seen).toHaveLength(1);   // 取消登記後不再呼叫
  });

  it("攔截器自己出錯不影響原本的錯誤", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const off = addInterceptor(() => { throw new Error("攔截器壞了"); });
    respond(404, { error: { code: "NOT_FOUND", message: "找不到" } });
    await expect(request("/api/x")).rejects.toMatchObject({ code: "NOT_FOUND" });
    off();
  });
});
