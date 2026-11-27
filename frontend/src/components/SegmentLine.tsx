/**
 * 逐字稿一句的共用版面（基線 TranscriptRow 與 M03 PlayableRow 共用，外觀一致）。
 *
 * 桌面：時間 │ 說話者 │ 內容 三欄，像劇本一樣好掃讀；手機：說話者在內容上方。
 * 沒有任何說話者的逐字稿只留時間與內容兩欄。狀態用「左側細線＋底色」表示：
 * highlight（點來源標亮，class 名 bg-yellow-100 為測試契約）、active（播放中）、idle。
 */
import type { ReactNode } from "react";
import type { Segment } from "../api/types";

const speakerCache = new WeakMap<object, boolean>();

/** 整份逐字稿有沒有任何說話者（每份逐字稿只算一次）。 */
export function hasSpeakers(segments: Segment[]): boolean {
  let v = speakerCache.get(segments);
  if (v === undefined) {
    v = segments.some((s) => Boolean(s.speaker));
    speakerCache.set(segments, v);
  }
  return v;
}

export type SegmentState = "highlight" | "active" | "idle";

export function segmentClass(state: SegmentState, clickable: boolean, withSpeakers: boolean): string {
  const cols = withSpeakers
    ? "grid-cols-[3.25rem_minmax(0,1fr)] sm:grid-cols-[3.25rem_6.5rem_minmax(0,1fr)]"
    : "grid-cols-[3.25rem_minmax(0,1fr)]";
  const tone =
    state === "highlight" ? "border-ink bg-yellow-100"
      : state === "active" ? "border-primary bg-steel-100"
        : `border-transparent ${clickable ? "hover:bg-steel-50" : ""}`;
  return `grid ${cols} items-baseline gap-x-3 rounded-lg border-l-[3px] px-3 py-2.5 transition-colors sm:gap-x-4 ${clickable ? "cursor-pointer" : ""} ${tone}`;
}

export function SegmentBody({ segment: s, time, withSpeakers }: { segment: Segment; time: ReactNode; withSpeakers: boolean }) {
  return (
    <>
      {time}
      {s.speaker && <span className="col-start-2 text-[13px] font-bold leading-6 text-steel-700">{s.speaker}</span>}
      <p className={`col-start-2 text-[15px] leading-7 text-ink ${withSpeakers ? "sm:col-start-3" : ""}`}>{s.text}</p>
    </>
  );
}

export const timeCellClass = "text-left text-[13px] font-semibold tabular-nums text-steel-600";
