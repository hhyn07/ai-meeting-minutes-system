/**
 * M03 的逐字稿句列（覆蓋基線的 result.transcript.row，priority 10，只在能播放時登記為顯示）。
 *
 * - 目前播放中的那一句有藍灰底色與深色左線；點來源標籤標亮的那一句是琥珀底色（基線行為，class 為 bg-yellow-100）。
 * - 點時間戳記按鈕（鍵盤可用）或點句子本身，就從該句 start_sec 開始播放；使用者正在選取文字時不觸發。
 * - 元件只用 useIsActive(idx)（布林值）訂閱播放進度，換句時只有前後兩列重繪。
 */
import type { MouseEvent } from "react";
import type { Segment } from "../../api/types";
import { hasSpeakers, SegmentBody, segmentClass } from "../../components/SegmentLine";
import { fmtTs } from "../../format";
import { useResult } from "../../result/ResultContext";
import type { MeetingProps } from "../../slots";
import { useIsActive } from "./playback";

export default function PlayableRow({ segment: s }: MeetingProps & { segment: Segment }) {
  const { meeting, highlightIdx, jumpTo } = useResult();
  const active = useIsActive(s.idx);
  const jump = () => jumpTo({ source_idx: s.idx, source_sec: s.start_sec });
  const onRowClick = (e: MouseEvent<HTMLLIElement>) => {
    if ((e.target as HTMLElement).closest("button")) return;     // 按鈕自己處理
    if (window.getSelection()?.toString()) return;               // 正在選取文字（要複製）：不要跳轉
    jump();
  };
  const withSpeakers = hasSpeakers(meeting.transcript);
  const state = highlightIdx === s.idx ? "highlight" : active ? "active" : "idle";
  return (
    <li id={`seg-${s.idx}`} data-active={active ? "true" : undefined} aria-current={active ? "true" : undefined}
      onClick={onRowClick} className={segmentClass(state, true, withSpeakers)}>
      <SegmentBody segment={s} withSpeakers={withSpeakers}
        time={
          <button type="button" onClick={jump} aria-label={`從 ${fmtTs(s.start_sec)} 開始播放`}
            className="rounded text-left text-[13px] tabular-nums text-ink-soft hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-steel-600">
            {fmtTs(s.start_sec)}
          </button>
        } />
    </li>
  );
}
