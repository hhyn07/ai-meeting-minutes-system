/** 逐字稿句列的狀態 class：既有測試以 bg-yellow-100 判斷「來源標亮」，此處守住這個契約。 */
import { describe, expect, it } from "vitest";
import type { Segment } from "../api/types";
import { hasSpeakers, segmentClass } from "./SegmentLine";

const seg = (idx: number, speaker: string | null): Segment =>
  ({ idx, start_sec: idx, end_sec: idx + 1, speaker, text: `t${idx}` }) as Segment;

describe("segmentClass", () => {
  it("只有 highlight 狀態含 bg-yellow-100；播放中與一般句子都不含", () => {
    expect(segmentClass("highlight", false, true)).toContain("bg-yellow-100");
    expect(segmentClass("active", true, true)).not.toContain("bg-yellow-100");
    expect(segmentClass("idle", true, true)).not.toContain("bg-yellow-100");
  });

  it("可點的句子有 cursor-pointer，唯讀的沒有", () => {
    expect(segmentClass("idle", true, false)).toContain("cursor-pointer");
    expect(segmentClass("idle", false, false)).not.toContain("cursor-pointer");
  });

  it("沒有說話者時只有兩欄", () => {
    expect(segmentClass("idle", false, false)).not.toContain("6.5rem");
    expect(segmentClass("idle", false, true)).toContain("6.5rem");
  });
});

describe("hasSpeakers", () => {
  it("任何一句有說話者就是 true；全部沒有就是 false", () => {
    expect(hasSpeakers([seg(0, null), seg(1, "小明")])).toBe(true);
    expect(hasSpeakers([seg(0, null), seg(1, null)])).toBe(false);
    expect(hasSpeakers([])).toBe(false);
  });
});
