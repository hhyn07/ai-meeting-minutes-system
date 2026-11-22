/** M03 的 API：音檔網址。 */
import { enc } from "../../api/http";

let resolver: ((meetingId: string) => string) | null = null;

/** 音檔網址。Mock 模式（沒有後端）由 mock.ts 換成瀏覽器內產生的測試音檔；M18 分享頁也可以換成分享連結的音檔網址。 */
export function audioUrl(meetingId: string): string {
  return resolver ? resolver(meetingId) : `/api/meetings/${enc(meetingId)}/audio`;
}

export function setAudioUrlResolver(fn: ((meetingId: string) => string) | null): void {
  resolver = fn;
}
