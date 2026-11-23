/** M04 rules.ts：與後端 edit_rules.py 逐項對應的驗證與鎖定計畫（純函式）。 */
import { describe, expect, it } from "vitest";
import {
  chars, checkContent, checkDue, checkKeyPoint, checkOverview, checkOwner, checkTask, isLocked, isManual, LIMITS,
  multiLine, planUpdate, singleLine,
} from "./rules";

const bad = (c: { ok: boolean }) => expect(c.ok).toBe(false);

describe("文字清理（與後端 single_line／multi_line 相同）", () => {
  it.each([
    ["  前後空白  ", "前後空白"],
    ["第一行\n第二行", "第一行 第二行"],
    ["第一行\r\n\r\n  第二行", "第一行 第二行"],
    ["A\u2028B\u2029C", "A B C"],
    ["Tab\t分隔", "Tab 分隔"],
    ["含\x00空字元\x07與\x1b控制", "含空字元與控制"],
    ["## 標題\n- 清單", "## 標題 - 清單"],
  ])("singleLine(%j) → %j", (raw, expected) => {
    expect(singleLine(raw)).toBe(expected);
  });

  it("multiLine 保留段落、統一換行", () => {
    expect(multiLine("  第一段\r\n\r\n第二段\r第三段\u2028  ")).toBe("第一段\n\n第二段\n第三段");
  });

  it("長度以碼位計算：emoji 算 1，與後端 len() 一致", () => {
    expect(chars("😀😀")).toBe(2);
    expect("😀😀".length).toBe(4);                       // 這就是不能用 .length 的原因
    expect(checkTask("😀".repeat(500)).ok).toBe(true);
    bad(checkTask("😀".repeat(501)));
  });
});

describe("必填文字", () => {
  it.each([[checkTask, 500], [checkContent, 500], [checkKeyPoint, 500], [checkOverview, 2000]])("上限邊界 %#", (check, limit) => {
    expect(check("好".repeat(limit)).ok).toBe(true);
    bad(check("好".repeat(limit + 1)));
    bad(check(""));
    bad(check("  \n\t "));
  });

  it("上限常數與規格書 §5.6 一致", () => {
    expect(LIMITS).toMatchObject({ overview: 2000, task: 500, content: 500, owner: 50, due: 50, keyPointsMin: 1, keyPointsMax: 7 });
  });

  it("概要保留段落，事項壓成單行", () => {
    expect(checkOverview("甲\n\n乙")).toEqual({ ok: true, value: "甲\n\n乙" });
    expect(checkTask("甲\n\n乙")).toEqual({ ok: true, value: "甲 乙" });
  });

  it("錯誤訊息不回顯使用者輸入", () => {
    const r = checkTask("機密-SECRET".repeat(100));
    expect(r.ok === false && r.error.includes("SECRET")).toBe(false);
  });
});

describe("負責人與期限", () => {
  it.each(["", "   ", "\n"])("負責人空白 %j → 未指定", (raw) => {
    expect(checkOwner(raw)).toEqual({ ok: true, value: "未指定" });
  });
  it("負責人上限 50 字", () => {
    expect(checkOwner("名".repeat(50)).ok).toBe(true);
    bad(checkOwner("名".repeat(51)));
  });
  it("期限空白 → null；上限 50 字", () => {
    expect(checkDue("  ")).toEqual({ ok: true, value: null });
    expect(checkDue(" 下週五 ")).toEqual({ ok: true, value: "下週五" });
    expect(checkDue("期".repeat(50)).ok).toBe(true);
    bad(checkDue("期".repeat(51)));
  });
});

describe("鎖定（K4）", () => {
  it("edited_by_user 或 manual ＝ 鎖定；勾選、新項目不算", () => {
    expect(isLocked({})).toBe(false);
    expect(isLocked({ edited_by_user: true })).toBe(true);
    expect(isLocked({ origin: "manual" })).toBe(true);
    expect(isLocked({ origin: "ai" })).toBe(false);
    expect(isManual({ origin: "manual" })).toBe(true);
  });
});

describe("planUpdate（與後端 plan_update 相同）", () => {
  const action = (o = {}) => ({ id: 1, owner: "小明", task: "補測試", due: "下週五", due_date: null, is_done: false, edited_by_user: false, is_new: false, origin: "ai" as const, ...o });
  const decision = (o = {}) => ({ id: 1, content: "採用 A", edited_by_user: false, is_new: false, origin: "ai" as const, ...o });

  it.each([["task", "改"], ["owner", "小華"], ["due", "明天"], ["due_date", "2026-12-01"], ["due", null]])("內容欄位 %s 改變 → 鎖定", (f, v) => {
    expect(planUpdate("action", action(), { [f]: v })).toEqual({ [f]: v, edited_by_user: true });
  });
  it("決議內容改變 → 鎖定", () => {
    expect(planUpdate("decision", decision(), { content: "改採 B" })).toEqual({ content: "改採 B", edited_by_user: true });
  });
  it("只勾選完成 → 不鎖定（驗收 1）", () => {
    expect(planUpdate("action", action(), { is_done: true })).toEqual({ is_done: true });
  });
  it("只確認 is_new → 不鎖定，且清除 is_new", () => {
    expect(planUpdate("action", action({ is_new: true }), { is_new: false })).toEqual({ is_new: false });
  });
  it("任何實際變更都清除 is_new", () => {
    expect(planUpdate("action", action({ is_new: true }), { is_done: true })).toEqual({ is_done: true, is_new: false });
    expect(planUpdate("action", action({ is_new: true }), { task: "改" })).toEqual({ task: "改", is_new: false, edited_by_user: true });
  });
  it("值沒變 → null（不送請求、不鎖定）", () => {
    expect(planUpdate("action", action(), { task: "補測試" })).toBeNull();
    expect(planUpdate("action", action(), { task: "補測試", owner: "小明", due: "下週五", is_done: false })).toBeNull();
    expect(planUpdate("action", action({ is_new: true }), { task: "補測試" })).toBeNull();
    expect(planUpdate("action", action(), { is_new: false })).toBeNull();
    expect(planUpdate("action", action({ due: null }), { due: null })).toBeNull();
    expect(planUpdate("decision", decision(), { content: "採用 A" })).toBeNull();
  });
  it("整列一起送出時，勾選只翻轉 is_done", () => {
    expect(planUpdate("action", action(), { task: "補測試", owner: "小明", due: "下週五", is_done: true })).toEqual({ is_done: true });
  });
});
