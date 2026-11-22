/** M03：播放狀態與純函式（不需要 DOM）。 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { audioUrl, setAudioUrlResolver } from "./api";
import {
  CONTEXT_INTERVAL_MS, PUBLISH_INTERVAL_MS, USER_SCROLL_PAUSE_MS, activeIndex, autoScrollAllowed, clampSec,
  isPlayable, playback, seekTarget,
} from "./playback";

const SEGS = [
  { idx: 0, start_sec: 0 }, { idx: 1, start_sec: 5 }, { idx: 2, start_sec: 12 }, { idx: 3, start_sec: 20 },
];

afterEach(() => {
  playback.reset();
  setAudioUrlResolver(null);
});

describe("isPlayable", () => {
  const base = { audio_available: true, has_timestamps: true, input_type: "audio" as const };
  it("有音檔、音檔輸入、有時間戳記才可播放", () => {
    expect(isPlayable(base)).toBe(true);
    expect(isPlayable({ ...base, audio_available: false })).toBe(false);   // 音檔已刪除
    expect(isPlayable({ ...base, has_timestamps: false })).toBe(false);    // 無時間戳記：只定位（K5）
    expect(isPlayable({ ...base, input_type: "transcript" })).toBe(false); // 逐字稿輸入
  });
});

describe("activeIndex：最後一個 start_sec ≤ 目前秒數的句子", () => {
  it.each([
    [-1, null], [0, 0], [4.99, 0], [5, 1], [11.9, 1], [12, 2], [19.99, 2], [20, 3], [9999, 3],
  ])("sec=%s → %s", (sec, expected) => {
    expect(activeIndex(SEGS, sec)).toBe(expected);
  });

  it("沒有逐字稿 → null；第一句不是從 0 秒開始時，還沒到第一句為 null", () => {
    expect(activeIndex([], 10)).toBeNull();
    expect(activeIndex([{ idx: 0, start_sec: 3 }], 1)).toBeNull();
  });

  it("回傳的是句子的 idx（不是陣列位置）；轉寫進行中逐字稿可能從非 0 開始", () => {
    expect(activeIndex([{ idx: 10, start_sec: 0 }, { idx: 11, start_sec: 4 }], 5)).toBe(11);
  });

  it("多句起點相同時取最後一句", () => {
    expect(activeIndex([{ idx: 0, start_sec: 0 }, { idx: 1, start_sec: 0 }, { idx: 2, start_sec: 8 }], 3)).toBe(1);
  });
});

describe("seekTarget：點來源標籤的播放起點", () => {
  it("有 source_idx 且找得到句子 → 該句的 start_sec（驗收 2：起點＝該句 start_sec）", () => {
    expect(seekTarget({ source_idx: 3, source_sec: 20 }, SEGS)).toBe(20);
    expect(seekTarget({ source_idx: 2, source_sec: 99 }, SEGS)).toBe(12);   // 以句子為準，不信來源上的秒數
  });
  it("找不到該句 → 退回 source_sec；P0 舊資料只有 source_sec", () => {
    expect(seekTarget({ source_idx: 50, source_sec: 7 }, SEGS)).toBe(7);
    expect(seekTarget({ source_idx: null, source_sec: 12 }, SEGS)).toBe(12);
  });
  it("來源未確認 → null（不跳轉）", () => {
    expect(seekTarget({ source_idx: null, source_sec: null }, SEGS)).toBeNull();
    expect(seekTarget({ source_idx: 50, source_sec: null }, SEGS)).toBeNull();
  });
});

describe("clampSec", () => {
  it("限制在 [0, 長度]；長度未知只限制下界；非有限值當 0", () => {
    expect(clampSec(-5, 100)).toBe(0);
    expect(clampSec(50, 100)).toBe(50);
    expect(clampSec(500, 100)).toBe(100);
    expect(clampSec(500, 0)).toBe(500);
    expect(clampSec(500, NaN)).toBe(500);
    expect(clampSec(500, Infinity)).toBe(500);
    expect(clampSec(NaN, 100)).toBe(0);
    expect(clampSec(Infinity, 100)).toBe(0);
  });
});

describe("autoScrollAllowed：使用者捲動後 5 秒內不自動捲動", () => {
  it("沒捲過（0）一律允許；5 秒內不允許；剛好 5 秒起允許", () => {
    expect(USER_SCROLL_PAUSE_MS).toBe(5000);
    expect(autoScrollAllowed(1000, 0)).toBe(true);
    expect(autoScrollAllowed(10_000, 9_000)).toBe(false);
    expect(autoScrollAllowed(13_999, 9_000)).toBe(false);
    expect(autoScrollAllowed(14_000, 9_000)).toBe(true);
  });
  it("更新頻率常數符合規格（≤ 4 次／秒）", () => {
    expect(1000 / PUBLISH_INTERVAL_MS).toBeLessThanOrEqual(4);
    expect(CONTEXT_INTERVAL_MS).toBeGreaterThanOrEqual(PUBLISH_INTERVAL_MS);
  });
});

describe("playback store", () => {
  it("只在值改變時通知；取消訂閱後不再通知；reset 回到初始", () => {
    const fn = vi.fn();
    const off = playback.subscribe(fn);
    playback.setActive(2);
    playback.setActive(2);
    expect(fn).toHaveBeenCalledTimes(1);
    playback.setPlaying(true);
    playback.setPlaying(true);
    expect(fn).toHaveBeenCalledTimes(2);
    expect([playback.getActive(), playback.getPlaying()]).toEqual([2, true]);
    playback.reset();
    expect([playback.getActive(), playback.getPlaying()]).toEqual([null, false]);
    expect(fn).toHaveBeenCalledTimes(3);
    off();
    playback.setActive(5);
    expect(fn).toHaveBeenCalledTimes(3);
  });
});

describe("audioUrl", () => {
  it("預設指向後端的音檔端點，id 會編碼", () => {
    expect(audioUrl("abc")).toBe("/api/meetings/abc/audio");
    expect(audioUrl("a/b c")).toBe("/api/meetings/a%2Fb%20c/audio");
  });
  it("可由 Mock 或 M18 換掉", () => {
    setAudioUrlResolver((id) => `blob:${id}`);
    expect(audioUrl("x")).toBe("blob:x");
    setAudioUrlResolver(null);
    expect(audioUrl("x")).toBe("/api/meetings/x/audio");
  });
});
