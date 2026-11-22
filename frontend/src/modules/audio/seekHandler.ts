import type { SourceRef } from "../../api/types";
import type { ResultContextValue } from "../../result/ResultContext";
import { isPlayable, seekTarget } from "./playback";

/**
 * result.jumpHandlers：點來源標籤（或逐字稿句子）時，若這場會議有音檔且有時間戳記，從該句 start_sec 起播放。
 * 沒有音檔、逐字稿輸入、無時間戳記、來源未確認時什麼都不做（基線處理器仍會切到逐字稿並標亮）。
 */
export function audioSeekHandler(src: SourceRef, ctx: ResultContextValue): void {
  if (!isPlayable(ctx.meeting)) return;
  const sec = seekTarget(src, ctx.meeting.transcript);
  if (sec !== null) ctx.seek(sec);
}
