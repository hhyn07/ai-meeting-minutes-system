/**
 * M03 前端：播放器、來源跳轉、逐字稿句列、跟隨捲動。
 *
 * jsdom 沒有真正的媒體引擎：HTMLMediaElement 的 currentTime／duration／readyState／paused／playbackRate 與
 * play／pause／load 由 installMediaStub() 以假實作取代；事件（timeupdate、play、pause、error…）由測試手動觸發。
 * 真正的播放、Range 與拖曳行為見 docs/modules/M03/PR1-audio-player.md 的瀏覽器實測。
 */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Meeting } from "../../api/types";
import { registerBaseline } from "../../baseline";
import { doneMeeting } from "../../mock/fixtures";
import { ResultContext, type ResultContextValue } from "../../result/ResultContext";
import ResultPage from "../../result/ResultPage";
import { TranscriptRow } from "../../result/blocks";
import { _restoreSlots, _snapshotSlots, getSlotItems } from "../../slots";
import AudioPlayer from "./AudioPlayer";
import FollowToggle from "./FollowToggle";
import PlayableRow from "./PlayableRow";
import { playback } from "./playback";
import { audioSeekHandler } from "./seekHandler";
// 模組入口只會執行一次（匯入有快取），所以在檔案載入時就登記（同 M02 的測試）
import "./index";

// ---------- 測試用的假媒體引擎 ----------

interface MediaState { currentTime: number; duration: number; readyState: number; paused: boolean; playbackRate: number }
const KEYS = ["currentTime", "duration", "readyState", "paused", "playbackRate"] as const;

function installMediaStub(init: Partial<MediaState> = {}) {
  const state: MediaState = { currentTime: 0, duration: 26, readyState: 4, paused: true, playbackRate: 1, ...init };
  const proto = HTMLMediaElement.prototype;
  const saved = KEYS.map((k) => [k, Object.getOwnPropertyDescriptor(proto, k)] as const);
  for (const k of KEYS) {
    Object.defineProperty(proto, k, {
      configurable: true,
      get: () => state[k],
      set: (v: never) => { (state as unknown as Record<string, unknown>)[k] = v; },
    });
  }
  const play = vi.spyOn(proto, "play").mockImplementation(() => { state.paused = false; return Promise.resolve(); });
  const pause = vi.spyOn(proto, "pause").mockImplementation(() => { state.paused = true; });
  const load = vi.spyOn(proto, "load").mockImplementation(() => {});
  return {
    state, play, pause, load,
    restore() {
      for (const [k, d] of saved) {
        if (d) Object.defineProperty(proto, k, d); else delete (proto as unknown as Record<string, unknown>)[k];
      }
    },
  };
}

const playable: Meeting = { ...doneMeeting, audio_available: true };

function makeCtx(meeting: Meeting, over: Partial<ResultContextValue> = {}): ResultContextValue {
  return {
    meeting, reload: vi.fn(), readOnly: false, processing: false, currentSec: 0, setCurrentSec: vi.fn(), seek: vi.fn(),
    setSeeker: vi.fn(), jumpTo: vi.fn(), highlightIdx: null, setHighlightIdx: vi.fn(), tab: "transcript", setTab: vi.fn(),
    busy: false, run: vi.fn(async () => {}), patchMeeting: vi.fn(),
    health: { llmConfigured: true, fakeLlm: false }, editing: false, setEditing: vi.fn(), ...over,
  };
}

const withCtx = (ctx: ResultContextValue, ui: ReactElement) =>
  render(<ResultContext.Provider value={ctx}>{ui}</ResultContext.Provider>);

let media: ReturnType<typeof installMediaStub>;
let saved: ReturnType<typeof _snapshotSlots>;

beforeEach(() => {
  media = installMediaStub();
  saved = _snapshotSlots();
  registerBaseline();
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  cleanup();
  playback.reset();
  _restoreSlots(saved);
  media.restore();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const audioEl = () => document.querySelector("audio") as HTMLAudioElement;

// ---------- AudioPlayer ----------

describe("AudioPlayer", () => {
  it("顯示播放器：區域、播放／暫停、倒退／快轉、進度條、速度，皆有 aria-label；音檔網址指向後端", () => {
    withCtx(makeCtx(playable), <AudioPlayer meeting={playable} />);
    expect(screen.getByRole("region", { name: "音檔播放器" })).toBeTruthy();
    for (const name of ["播放", "倒退 10 秒", "快轉 10 秒"]) expect(screen.getByRole("button", { name })).toBeTruthy();
    expect(screen.getByRole("slider", { name: "播放進度" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "播放速度" })).toBeTruthy();
    expect(audioEl().getAttribute("src")).toBe("/api/meetings/demo-done/audio");
    expect(audioEl().getAttribute("preload")).toBe("metadata");
  });

  it("手機精簡列：倒退、快轉與速度在小螢幕隱藏（hidden sm:…），播放／暫停與進度仍在", () => {
    withCtx(makeCtx(playable), <AudioPlayer meeting={playable} />);
    expect(screen.getByRole("button", { name: "倒退 10 秒" }).className).toContain("hidden");
    expect(screen.getByRole("combobox", { name: "播放速度" }).className).toContain("hidden");
    expect(screen.getByRole("button", { name: "播放" }).className).not.toContain("hidden");
  });

  it("把 seek 註冊給 ResultContext，卸載時取消", () => {
    const ctx = makeCtx(playable);
    const { unmount } = withCtx(ctx, <AudioPlayer meeting={playable} />);
    expect(ctx.setSeeker).toHaveBeenCalledWith(expect.any(Function));
    unmount();
    expect(ctx.setSeeker).toHaveBeenLastCalledWith(null);
  });

  it("seek(20)：從 20 秒開始播放，立刻發布位置（標亮第 3 句）", () => {
    const ctx = makeCtx(playable);
    withCtx(ctx, <AudioPlayer meeting={playable} />);
    const seek = (ctx.setSeeker as ReturnType<typeof vi.fn>).mock.calls[0][0] as (s: number) => void;
    act(() => seek(20));
    expect(media.state.currentTime).toBe(20);
    expect(media.play).toHaveBeenCalledTimes(1);
    expect(ctx.setCurrentSec).toHaveBeenLastCalledWith(20);
    expect(playback.getActive()).toBe(3);
  });

  it("seek 超出長度時限制在音檔長度；負數限制為 0", () => {
    const ctx = makeCtx(playable);
    withCtx(ctx, <AudioPlayer meeting={playable} />);
    const seek = (ctx.setSeeker as ReturnType<typeof vi.fn>).mock.calls[0][0] as (s: number) => void;
    act(() => seek(9999));
    expect(media.state.currentTime).toBe(26);
    act(() => seek(-3));
    expect(media.state.currentTime).toBe(0);
  });

  it("中繼資料還沒載入（readyState 0）：先記下目標，loadedmetadata 之後才跳", () => {
    media.state.readyState = 0;
    const ctx = makeCtx(playable);
    withCtx(ctx, <AudioPlayer meeting={playable} />);
    const seek = (ctx.setSeeker as ReturnType<typeof vi.fn>).mock.calls[0][0] as (s: number) => void;
    act(() => seek(12));
    expect(media.state.currentTime).toBe(0);
    expect(media.play).toHaveBeenCalled();
    media.state.readyState = 1;
    fireEvent.loadedMetadata(audioEl());
    expect(media.state.currentTime).toBe(12);
  });

  it("播放／暫停按鈕：點擊呼叫 play／pause，標籤隨 play／pause 事件切換", () => {
    withCtx(makeCtx(playable), <AudioPlayer meeting={playable} />);
    fireEvent.click(screen.getByRole("button", { name: "播放" }));
    expect(media.play).toHaveBeenCalledTimes(1);
    fireEvent.play(audioEl());
    expect(playback.getPlaying()).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "暫停" }));
    expect(media.pause).toHaveBeenCalledTimes(1);
    fireEvent.pause(audioEl());
    expect(screen.getByRole("button", { name: "播放" })).toBeTruthy();
    expect(playback.getPlaying()).toBe(false);
  });

  it("拖曳進度條：移動播放位置，但不改變播放／暫停", () => {
    withCtx(makeCtx(playable), <AudioPlayer meeting={playable} />);
    fireEvent.change(screen.getByRole("slider", { name: "播放進度" }), { target: { value: "12" } });
    expect(media.state.currentTime).toBe(12);
    expect(media.play).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "快轉 10 秒" }));
    expect(media.state.currentTime).toBe(22);
    fireEvent.click(screen.getByRole("button", { name: "倒退 10 秒" }));
    expect(media.state.currentTime).toBe(12);
  });

  it("timeupdate：發布位置的頻率 ≤ 4 次／秒，ResultContext.currentSec 約每秒一次", () => {
    const ctx = makeCtx(playable);
    withCtx(ctx, <AudioPlayer meeting={playable} />);
    let now = 10_000;
    vi.spyOn(performance, "now").mockImplementation(() => now);
    const tick = (t: number, sec: number) => {
      now = t;
      media.state.currentTime = sec;
      fireEvent.timeUpdate(audioEl());
    };
    tick(10_000, 6);                         // 第一次：發布（第 1 句）
    expect(playback.getActive()).toBe(1);
    tick(10_100, 13);                        // 距上次 100 ms：略過，仍是第 1 句
    expect(playback.getActive()).toBe(1);
    tick(10_250, 13);                        // 250 ms：發布（第 2 句）
    expect(playback.getActive()).toBe(2);
    expect(ctx.setCurrentSec).toHaveBeenCalledTimes(1);     // 1 秒內只更新一次
    tick(11_250, 21);
    expect(ctx.setCurrentSec).toHaveBeenCalledTimes(2);
    expect(playback.getActive()).toBe(3);
  });

  it("暫停時立刻發布最後位置", () => {
    const ctx = makeCtx(playable);
    withCtx(ctx, <AudioPlayer meeting={playable} />);
    media.state.currentTime = 7;
    fireEvent.pause(audioEl());
    expect(ctx.setCurrentSec).toHaveBeenLastCalledWith(7);
  });

  it("載入失敗（例如音檔已被刪除）：role=alert 與「重新載入」", () => {
    withCtx(makeCtx(playable), <AudioPlayer meeting={playable} />);
    fireEvent.error(audioEl());
    expect(screen.getByRole("alert").textContent).toContain("音檔載入失敗");
    fireEvent.click(screen.getByRole("button", { name: "重新載入" }));
    expect(media.load).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("瀏覽器阻擋自動播放：提示按播放鍵；AbortError（被別的跳轉打斷）不算錯誤", async () => {
    media.play.mockImplementationOnce(() => Promise.reject(new DOMException("blocked", "NotAllowedError")));
    const ctx = makeCtx(playable);
    withCtx(ctx, <AudioPlayer meeting={playable} />);
    const seek = (ctx.setSeeker as ReturnType<typeof vi.fn>).mock.calls[0][0] as (s: number) => void;
    await act(async () => seek(5));
    expect(screen.getByRole("alert").textContent).toContain("阻擋了自動播放");
    media.play.mockImplementationOnce(() => Promise.reject(new DOMException("interrupted", "AbortError")));
    await act(async () => seek(6));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("沒有長度的音檔（webm 的 Infinity）改用後端量到的長度", () => {
    media.state.duration = Infinity;
    withCtx(makeCtx(playable), <AudioPlayer meeting={playable} />);
    fireEvent.loadedMetadata(audioEl());
    expect(screen.getByRole("slider", { name: "播放進度" }).getAttribute("max")).toBe("26");
  });

  it("卸載時暫停並清除播放狀態", () => {
    const { unmount } = withCtx(makeCtx(playable), <AudioPlayer meeting={playable} />);
    playback.setActive(2);
    playback.setPlaying(true);
    unmount();
    expect(media.pause).toHaveBeenCalled();
    expect([playback.getActive(), playback.getPlaying()]).toEqual([null, false]);
  });
});

// ---------- 槽位登記 ----------

describe("槽位登記", () => {
  it("播放器只在 audio_available 時顯示（驗收 3：音檔已刪除或逐字稿輸入不顯示）", () => {
    const ids = (m: Meeting) => getSlotItems("result.topbar", { meeting: m }).map((x) => x.id);
    expect(ids(playable)).toEqual(["audioPlayer"]);
    expect(ids(doneMeeting)).toEqual([]);
    expect(ids({ ...playable, audio_available: false })).toEqual([]);
    expect(ids({ ...doneMeeting, input_type: "transcript", has_timestamps: false })).toEqual([]);
  });

  it("句列：可播放時由 M03 覆蓋；否則仍是基線句列", () => {
    const seg = playable.transcript[0];
    const first = (m: Meeting) => getSlotItems("result.transcript.row", { meeting: m, segment: seg })[0].component;
    expect(first(playable)).toBe(PlayableRow);
    expect(first(doneMeeting)).toBe(TranscriptRow);
    expect(first({ ...playable, has_timestamps: false })).toBe(TranscriptRow);
  });

  it("跳轉處理器：基線（100）先切分頁，M03（200）再播放；工具列只在可播放時有「跟隨播放位置」", () => {
    const ctx = makeCtx(playable);
    expect(getSlotItems("result.jumpHandlers", ctx).map((h) => h.id)).toEqual(["transcript", "audioSeek"]);
    expect(getSlotItems("result.transcript.toolbar", { meeting: playable }).map((x) => x.id)).toEqual(["followToggle"]);
    expect(getSlotItems("result.transcript.toolbar", { meeting: doneMeeting })).toEqual([]);
  });
});

// ---------- 跳轉處理器 ----------

describe("audioSeekHandler", () => {
  it("有音檔：從該句 start_sec 播放", () => {
    const ctx = makeCtx(playable);
    audioSeekHandler({ source_idx: 3, source_sec: 20 }, ctx);
    expect(ctx.seek).toHaveBeenCalledWith(20);
    audioSeekHandler({ source_idx: null, source_sec: 12 }, ctx);      // P0 舊資料只有秒數
    expect(ctx.seek).toHaveBeenLastCalledWith(12);
  });

  it.each([
    ["音檔已刪除", { audio_available: false }],
    ["逐字稿輸入", { input_type: "transcript" as const, audio_available: false, has_timestamps: false }],
    ["沒有時間戳記", { has_timestamps: false }],
  ])("%s：只定位，不播放", (_name, over) => {
    const ctx = makeCtx({ ...playable, ...over });
    audioSeekHandler({ source_idx: 3, source_sec: 20 }, ctx);
    expect(ctx.seek).not.toHaveBeenCalled();
  });

  it("來源未確認：不跳轉", () => {
    const ctx = makeCtx(playable);
    audioSeekHandler({ source_idx: null, source_sec: null }, ctx);
    expect(ctx.seek).not.toHaveBeenCalled();
  });
});

// ---------- PlayableRow ----------

describe("PlayableRow", () => {
  const seg = playable.transcript[2];   // idx 2，12 秒
  const row = (ctx = makeCtx(playable)) =>
    withCtx(ctx, <ol><PlayableRow meeting={playable} segment={seg} /></ol>);

  it("點句子本身：跳轉並播放該句", () => {
    const ctx = makeCtx(playable);
    row(ctx);
    fireEvent.click(screen.getByText(seg.text));
    expect(ctx.jumpTo).toHaveBeenCalledWith({ source_idx: 2, source_sec: 12 });
  });

  it("點時間戳記按鈕（鍵盤可操作）：只跳轉一次，有 aria-label", () => {
    const ctx = makeCtx(playable);
    row(ctx);
    fireEvent.click(screen.getByRole("button", { name: "從 00:12 開始播放" }));
    expect(ctx.jumpTo).toHaveBeenCalledTimes(1);
  });

  it("使用者正在選取文字時，點擊不跳轉", () => {
    const ctx = makeCtx(playable);
    row(ctx);
    vi.spyOn(window, "getSelection").mockReturnValue({ toString: () => "測試資料" } as unknown as Selection);
    fireEvent.click(screen.getByText(seg.text));
    expect(ctx.jumpTo).not.toHaveBeenCalled();
  });

  it("播放中的句子有標記（aria-current、data-active），其他句子沒有", () => {
    row();
    const li = document.getElementById("seg-2")!;
    expect(li.getAttribute("data-active")).toBeNull();
    act(() => playback.setActive(2));
    expect(li.getAttribute("data-active")).toBe("true");
    expect(li.getAttribute("aria-current")).toBe("true");
    act(() => playback.setActive(3));
    expect(li.getAttribute("data-active")).toBeNull();
  });

  it("來源標亮（黃色）優先於播放中底色；保留基線的 id（seg-N）供捲動定位", () => {
    row(makeCtx(playable, { highlightIdx: 2 }));
    const li = document.getElementById("seg-2")!;
    expect(li.className).toContain("bg-yellow-100");
  });
});

// ---------- FollowToggle ----------

describe("FollowToggle：跟隨播放位置", () => {
  const mount = () => {
    for (const i of [1, 2, 3, 4]) {
      const el = document.createElement("div");
      el.id = `seg-${i}`;
      document.body.appendChild(el);
    }
    return withCtx(makeCtx(playable), <FollowToggle />);
  };
  afterEach(() => { document.querySelectorAll("[id^='seg-']").forEach((e) => e.remove()); });
  const scrolled = () => (Element.prototype.scrollIntoView as ReturnType<typeof vi.fn>);

  it("播放中換句時捲到該句（置中）；沒在播放時不捲", () => {
    mount();
    act(() => playback.setActive(1));
    expect(scrolled()).not.toHaveBeenCalled();
    act(() => playback.setPlaying(true));
    expect(scrolled()).toHaveBeenCalledTimes(1);
    expect(scrolled()).toHaveBeenCalledWith({ block: "center", behavior: "smooth" });
    act(() => playback.setActive(2));
    expect(scrolled()).toHaveBeenCalledTimes(2);
  });

  it("使用者捲動（滾輪、觸控、捲動鍵）後 5 秒內不自動捲動，之後恢復", () => {
    mount();
    act(() => { playback.setPlaying(true); playback.setActive(1); });
    scrolled().mockClear();
    let t = 1_000_000;
    vi.spyOn(Date, "now").mockImplementation(() => t);
    fireEvent.wheel(window);
    act(() => playback.setActive(2));
    expect(scrolled()).not.toHaveBeenCalled();
    t += 4_999;
    act(() => playback.setActive(3));
    expect(scrolled()).not.toHaveBeenCalled();
    t += 2;
    act(() => playback.setActive(4));
    expect(scrolled()).toHaveBeenCalledTimes(1);
    // 觸控與鍵盤同樣算使用者捲動
    fireEvent.touchMove(window);
    act(() => playback.setActive(1));
    expect(scrolled()).toHaveBeenCalledTimes(1);
    t += 5_000;
    fireEvent.keyDown(window, { key: "PageDown" });
    act(() => playback.setActive(2));
    expect(scrolled()).toHaveBeenCalledTimes(1);
  });

  it("在輸入欄位按方向鍵不算使用者捲動", () => {
    mount();
    act(() => { playback.setPlaying(true); playback.setActive(1); });
    scrolled().mockClear();
    const input = document.createElement("input");
    document.body.appendChild(input);
    fireEvent.keyDown(input, { key: "ArrowDown" });
    act(() => playback.setActive(2));
    expect(scrolled()).toHaveBeenCalledTimes(1);
    input.remove();
  });

  it("取消勾選後不再自動捲動", () => {
    mount();
    fireEvent.click(screen.getByRole("checkbox", { name: "跟隨播放位置" }));
    act(() => { playback.setPlaying(true); playback.setActive(1); });
    expect(scrolled()).not.toHaveBeenCalled();
  });
});

// ---------- 整合：結果頁（驗收 1～3） ----------

function serve(meetings: Meeting[]) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/health") return new Response(JSON.stringify({ llm_configured: true, fake_llm: false }));
    const m = meetings.find((x) => url === `/api/meetings/${x.id}`);
    return m
      ? new Response(JSON.stringify(m))
      : new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "找不到這場會議" } }), { status: 404 });
  }));
}
const open = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/meetings/:id" element={<ResultPage />} /></Routes>
    </MemoryRouter>,
  );

describe("結果頁整合", () => {
  it("驗收 1、2：點待辦的來源標籤 → 切到逐字稿並標亮該句，播放起點＝該句 start_sec", async () => {
    serve([playable]);
    open("/meetings/demo-done");
    await screen.findByRole("region", { name: "音檔播放器" });
    fireEvent.click(screen.getByRole("button", { name: "00:12" }));           // 待辦 1 的來源：第 2 句（12 秒）
    expect(screen.getByRole("tab", { selected: true }).textContent).toContain("逐字稿");
    expect(document.getElementById("seg-2")!.className).toContain("bg-yellow-100");
    expect(media.state.currentTime).toBe(12);
    expect(media.play).toHaveBeenCalledTimes(1);
  });

  it("點逐字稿的任一句也會從該句播放", async () => {
    serve([playable]);
    open("/meetings/demo-done?tab=transcript");
    await screen.findByRole("region", { name: "音檔播放器" });
    fireEvent.click(await screen.findByText(playable.transcript[3].text));
    expect(media.state.currentTime).toBe(20);
    expect(media.play).toHaveBeenCalled();
  });

  it("驗收 3：音檔已刪除 → 沒有播放器，來源標籤仍定位到逐字稿，不播放", async () => {
    serve([{ ...playable, audio_available: false }]);
    open("/meetings/demo-done");
    await screen.findByText(doneMeeting.summary!.overview);
    expect(screen.queryByRole("region", { name: "音檔播放器" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "00:12" }));
    expect(screen.getByRole("tab", { selected: true }).textContent).toContain("逐字稿");
    expect(document.getElementById("seg-2")!.className).toContain("bg-yellow-100");
    expect(media.play).not.toHaveBeenCalled();
  });

  it("驗收 3：逐字稿輸入的會議 → 沒有播放器、不播放、句列是基線版（沒有播放按鈕）", async () => {
    serve([{ ...doneMeeting, input_type: "transcript", has_timestamps: false, audio_available: false }]);
    open("/meetings/demo-done?tab=transcript");
    await screen.findByText(doneMeeting.transcript[0].text);
    expect(screen.queryByRole("region", { name: "音檔播放器" })).toBeNull();
    expect(screen.queryByRole("button", { name: /開始播放/ })).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "跟隨播放位置" })).toBeNull();
  });
});
