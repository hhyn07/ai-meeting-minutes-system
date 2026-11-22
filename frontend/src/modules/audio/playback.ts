/**
 * M03 播放狀態與純函式（不依賴 React 元件，方便單獨測試）。
 *
 * 為什麼不把「目前播到哪一句」放進 ResultContext：ResultContext 的值一變，所有 useResult() 的元件都會重繪
 * （S0B-008 的疑慮：1000 句的逐字稿若每秒重繪 4 次可能卡頓）。所以：
 * - 播放器自己的進度條用元件內部 state（只有播放器重繪）；
 * - 「哪一句正在播」放在這個小型外部 store，逐字稿的每一列只訂閱「我是不是目前這一句」的布林值，
 *   換句時只有前後兩列重繪；
 * - ResultContext.currentSec 依規格仍會更新，但最多每秒一次（外加暫停、拖曳、跳轉時立刻更新）。
 */
import { useSyncExternalStore } from "react";
import type { Meeting, Segment, SourceRef } from "../../api/types";

/** 使用者手動捲動後，這段時間內逐字稿不自動捲動（規格書 §5.5）。 */
export const USER_SCROLL_PAUSE_MS = 5000;
/** 播放器對外發布位置的最短間隔（≤ 4 次／秒）。 */
export const PUBLISH_INTERVAL_MS = 250;
/** ResultContext.currentSec 的更新間隔（見檔頭說明）。 */
export const CONTEXT_INTERVAL_MS = 1000;

/** 這場會議能不能「從句子跳到音檔」：有音檔、是音檔輸入、而且有時間戳記（K5：無時間戳記只定位不播放）。 */
export function isPlayable(m: Pick<Meeting, "audio_available" | "has_timestamps" | "input_type">): boolean {
  return m.audio_available && m.has_timestamps && m.input_type === "audio";
}

/** 目前播放位置對應的句子：最後一個 start_sec ≤ sec 的句子的 idx；還沒到第一句（或沒有逐字稿）回傳 null。 */
export function activeIndex(segments: ReadonlyArray<Pick<Segment, "idx" | "start_sec">>, sec: number): number | null {
  for (let i = segments.length - 1; i >= 0; i--) {
    if (segments[i].start_sec <= sec) return segments[i].idx;
  }
  return null;
}

/**
 * 點來源標籤時的播放起點（秒）。有 source_idx 且找得到該句 → 該句的 start_sec（規格書 §5.5 驗收 2：
 * 播放起點＝該句 start_sec）；否則（P0 舊資料只有 source_sec）用 source_sec；來源未確認回傳 null。
 */
export function seekTarget(src: SourceRef, segments: ReadonlyArray<Pick<Segment, "idx" | "start_sec">>): number | null {
  if (src.source_idx !== null) {
    const seg = segments.find((s) => s.idx === src.source_idx);
    if (seg) return seg.start_sec;
  }
  return src.source_sec;
}

/** 把秒數限制在 [0, 長度]；長度未知（0 或非有限值）時只限制下界。 */
export function clampSec(sec: number, duration: number): number {
  const t = Number.isFinite(sec) ? Math.max(0, sec) : 0;
  return Number.isFinite(duration) && duration > 0 ? Math.min(t, duration) : t;
}

/** 使用者手動捲動後的暫停期間內不自動捲動。lastUserScrollAt 為 0 表示從來沒捲過。 */
export function autoScrollAllowed(now: number, lastUserScrollAt: number, pauseMs = USER_SCROLL_PAUSE_MS): boolean {
  return lastUserScrollAt === 0 || now - lastUserScrollAt >= pauseMs;
}

// ---------- 外部 store：目前播放中的句子 ----------

type Listener = () => void;
const listeners = new Set<Listener>();
let active: number | null = null;
let playing = false;

function emit() {
  listeners.forEach((l) => l());
}

export const playback = {
  getActive: (): number | null => active,
  getPlaying: (): boolean => playing,
  setActive(idx: number | null) {
    if (idx !== active) {
      active = idx;
      emit();
    }
  },
  setPlaying(v: boolean) {
    if (v !== playing) {
      playing = v;
      emit();
    }
  },
  /** 播放器卸載時呼叫（切換會議、音檔被刪除）。 */
  reset() {
    active = null;
    playing = false;
    emit();
  },
  subscribe(l: Listener): () => void {
    listeners.add(l);
    return () => listeners.delete(l);
  },
};

export const useActiveIdx = (): number | null => useSyncExternalStore(playback.subscribe, playback.getActive);
export const usePlaying = (): boolean => useSyncExternalStore(playback.subscribe, playback.getPlaying);
/** 這一句是不是正在播：快照是布林值，所以換句時只有前後兩列重繪。 */
export const useIsActive = (idx: number): boolean =>
  useSyncExternalStore(playback.subscribe, () => playback.getActive() === idx);
