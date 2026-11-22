/**
 * M03 的逐字稿句列（覆蓋基線的 result.transcript.row，priority 10，只在能播放時登記為顯示）。
 *
 * - 目前播放中的那一句有底色（indigo）；點來源標籤標亮的那一句仍是黃色（基線行為）。
 * - 點時間戳記按鈕（鍵盤可用）或點句子本身，就從該句 start_sec 開始播放；使用者正在選取文字時不觸發。
 * - 元件只用 useIsActive(idx)（布林值）訂閱播放進度，換句時只有前後兩列重繪。
 */
import type { MouseEvent } from "react";
import type { Segment } from "../../api/types";
import { fmtTs } from "../../format";
import { useResult } from "../../result/ResultContext";
import type { MeetingProps } from "../../slots";
import { useIsActive } from "./playback";

export default function PlayableRow({ segment: s }: MeetingProps & { segment: Segment }) {
  const { highlightIdx, jumpTo } = useResult();
  const active = useIsActive(s.idx);
  const jump = () => jumpTo({ source_idx: s.idx, source_sec: s.start_sec });
  const onRowClick = (e: MouseEvent<HTMLLIElement>) => {
    if ((e.target as HTMLElement).closest("button")) return;     // 按鈕自己處理
    if (window.getSelection()?.toString()) return;               // 正在選取文字（要複製）：不要跳轉
    jump();
  };
  const tint = highlightIdx === s.idx ? "bg-yellow-100" : active ? "bg-indigo-50 ring-1 ring-indigo-200" : "hover:bg-slate-50";
  return (
    <li id={`seg-${s.idx}`} data-active={active ? "true" : undefined} aria-current={active ? "true" : undefined}
      onClick={onRowClick} className={`flex cursor-pointer gap-3 rounded px-2 py-1 ${tint}`}>
      <button type="button" onClick={jump} aria-label={`從 ${fmtTs(s.start_sec)} 開始播放`}
        className="w-14 shrink-0 text-left font-mono text-slate-500 hover:text-indigo-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-indigo-600">
        [{fmtTs(s.start_sec)}]
      </button>
      <span>
        {s.speaker && <span className="mr-1 font-medium text-slate-700">{s.speaker}：</span>}
        {s.text}
      </span>
    </li>
  );
}
