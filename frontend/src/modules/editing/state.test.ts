/** M04 state.ts：對 Meeting 的不可變更新（樂觀更新與還原的基礎）。 */
import { describe, expect, it } from "vitest";
import type { ActionItem, Meeting } from "../../api/types";
import { doneMeeting } from "../../mock/fixtures";
import {
  indexOfItem, insertItem, itemsOf, normalizePoints, patchItem, patchSummary, pointsPayload, removeItem, replaceItem,
} from "./state";

const m0: Meeting = structuredClone(doneMeeting);
const a = (id: number, task = `t${id}`): ActionItem => ({ id, owner: "x", task, due: null, is_done: false, source_idx: null, source_sec: null });
const base: Meeting = { ...m0, action_items: [a(1), a(2), a(3)] };

describe("待辦與決議的不可變更新", () => {
  it("replaceItem／patchItem 只改指定 id，不改原物件", () => {
    const next = replaceItem(base, "action", 2, a(2, "新"));
    expect(next.action_items!.map((x) => x.task)).toEqual(["t1", "新", "t3"]);
    expect(base.action_items![1].task).toBe("t2");
    expect(patchItem(base, "action", 3, { is_done: true }).action_items![2].is_done).toBe(true);
    expect(base.action_items![2].is_done).toBe(false);
  });
  it("找不到 id → 原物件不變（例如回應到達前使用者已刪除）", () => {
    expect(replaceItem(base, "action", 99, a(99))).toBe(base);
    expect(patchItem(base, "action", 99, { is_done: true })).toBe(base);
  });
  it("removeItem 與 insertItem 可還原到原位置", () => {
    const index = indexOfItem(base, "action", 2);
    const removed = removeItem(base, "action", 2);
    expect(removed.action_items!.map((x) => x.id)).toEqual([1, 3]);
    expect(insertItem(removed, "action", a(2), index).action_items!.map((x) => x.id)).toEqual([1, 2, 3]);
  });
  it("insertItem：預設加到最後、index 超出範圍時夾住、相同 id 不重複", () => {
    expect(insertItem(base, "action", a(4)).action_items!.map((x) => x.id)).toEqual([1, 2, 3, 4]);
    expect(insertItem(base, "action", a(0), -5).action_items![0].id).toBe(0);
    expect(insertItem(base, "action", a(9), 99).action_items!.map((x) => x.id)).toEqual([1, 2, 3, 9]);
    expect(insertItem(base, "action", a(2))).toBe(base);
  });
  it("決議用同樣的函式", () => {
    const next = removeItem(base, "decision", m0.decisions![0].id);
    expect(itemsOf(next, "decision")).toHaveLength(0);
    expect(itemsOf({ ...base, action_items: null }, "action")).toEqual([]);
  });
  it("連續樂觀新增再失敗還原：不影響其他進行中的項目", () => {
    const t1 = a(-1), t2 = a(-2);
    let cur = insertItem(insertItem(base, "action", t1), "action", t2);
    cur = removeItem(cur, "action", t1.id);                       // t1 失敗 → 只移除 t1
    expect(cur.action_items!.map((x) => x.id)).toEqual([1, 2, 3, -2]);
  });
});

describe("摘要", () => {
  it("patchSummary 只改指定欄位；沒有摘要時原樣回傳", () => {
    const next = patchSummary(base, { overview: "新", edited_by_user: true });
    expect(next.summary).toMatchObject({ overview: "新", edited_by_user: true });
    expect(next.summary!.key_points).toBe(base.summary!.key_points);
    expect(patchSummary({ ...base, summary: null }, { overview: "x" }).summary).toBeNull();
  });
  it("normalizePoints：舊資料的字串轉物件（K6）", () => {
    expect(normalizePoints({ overview: "o", key_points: ["舊重點", { text: "新", source_idx: 1, source_sec: 5 }] })).toEqual([
      { text: "舊重點", source_idx: null, source_sec: null }, { text: "新", source_idx: 1, source_sec: 5 }]);
    expect(normalizePoints(null)).toEqual([]);
  });
  it("pointsPayload 不送 source_sec（K5：由伺服器回填）", () => {
    expect(pointsPayload([{ text: "a", source_idx: 2, source_sec: 99 }])).toEqual([{ text: "a", source_idx: 2 }]);
  });
});
