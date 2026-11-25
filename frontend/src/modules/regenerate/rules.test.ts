/** M05 rules.ts：判斷規則（純函式）。 */
import { describe, expect, it } from "vitest";
import { disabledReason, failureOf, formatGeneratedAt, isRegenerating, isStale, KEPT_ITEMS } from "./rules";

const summary = { overview: "x", key_points: [] };

describe("isRegenerating：summarizing 且已有摘要（K7）", () => {
  it.each([
    ["summarizing", summary, true],
    ["summarizing", null, false],          // 第一次生成中：沒有摘要
    ["summarizing", undefined, false],
    ["done", summary, false],
    ["queued", summary, false],
    ["failed", summary, false],
  ] as const)("%s／%j → %s", (status, s, expected) => {
    expect(isRegenerating({ status, summary: s })).toBe(expected);
  });
});

describe("failureOf：done 且 error_message 非空", () => {
  it.each([
    ["done", "Gemini 額度已達上限", "Gemini 額度已達上限"],
    ["done", null, null],
    ["done", "", null],
    ["done", "   ", null],
    ["failed", "處理失敗", null],          // failed 是基線的失敗橫幅，不是重新生成失敗
    ["summarizing", "舊的失敗原因", null],
  ] as const)("%s／%j → %j", (status, msg, expected) => {
    expect(failureOf({ status, error_message: msg })).toBe(expected);
  });
});

describe("isStale", () => {
  it("只有 done 且 summary_stale 為 true", () => {
    expect(isStale({ status: "done", summary_stale: true })).toBe(true);
    expect(isStale({ status: "done", summary_stale: false })).toBe(false);
    expect(isStale({ status: "done" })).toBe(false);                      // 舊後端沒有這個欄位
    expect(isStale({ status: "summarizing", summary_stale: true })).toBe(false);
  });
});

describe("disabledReason", () => {
  it("處理中優先，其次 busy，否則可按", () => {
    expect(disabledReason({ processing: true, busy: true })).toBe("處理中無法重新產生");
    expect(disabledReason({ processing: false, busy: true })).toContain("稍候");
    expect(disabledReason({ processing: false, busy: false })).toBeNull();
  });
});

describe("formatGeneratedAt", () => {
  it("空值與無法解析回傳 null；有效時間回傳非空字串", () => {
    expect(formatGeneratedAt(null)).toBeNull();
    expect(formatGeneratedAt(undefined)).toBeNull();
    expect(formatGeneratedAt("")).toBeNull();
    expect(formatGeneratedAt("不是時間")).toBeNull();
    expect(formatGeneratedAt("2026-11-24T10:00:00+00:00")).toMatch(/2026/);
  });
});

describe("保留清單", () => {
  it("涵蓋鎖定、手動新增、已完成三類（K4）", () => {
    expect(KEPT_ITEMS).toHaveLength(3);
    expect(KEPT_ITEMS.join("")).toMatch(/修改過.*手動新增.*已勾選完成/);
  });
});
