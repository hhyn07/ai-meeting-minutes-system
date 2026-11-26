/** M06 放進各槽位的元件。 */
import type { MeetingListItem } from "../../api/types";
import { useResult } from "../../result/ResultContext";
import LoadDemoButton from "./LoadDemoButton";
import { useDemoEnabled } from "./useDemo";

/** list.empty：列表空狀態（還沒有任何會議）。DEMO_MODE 沒開時什麼都不顯示。 */
export function ListEmptyDemo() {
  const enabled = useDemoEnabled();
  if (!enabled) return null;
  return (
    <div className="mt-6 border-t pt-5">
      <p className="text-sm text-slate-600">想先看看效果？不需要上傳音檔，也不需要金鑰。</p>
      <div className="mt-3"><LoadDemoButton /></div>
    </div>
  );
}

/** new.options：新增頁（在表單內）。 */
export function NewOptionsDemo() {
  const enabled = useDemoEnabled();
  if (!enabled) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3 border-t pt-3">
      <LoadDemoButton />
      <span className="text-xs text-slate-500">一鍵載入一場內建的自編會議（逐字稿、摘要、待辦、決議與音檔），不呼叫 AI。</span>
    </div>
  );
}

/** list.rowBadges：標示示範會議。 */
export function DemoBadge({ meeting }: { meeting: MeetingListItem }) {
  return (
    <span className="rounded-full bg-violet-100 px-2 py-0.5 text-xs text-violet-800" title="內建的示範資料，不是真實會議" data-testid={`demo-badge-${meeting.id}`}>
      示範
    </span>
  );
}

/** result.banner：說明這是示範資料（音檔是合成音，不是語音）。 */
export function DemoBanner() {
  const { meeting } = useResult();
  return (
    <p className="rounded-md bg-violet-50 px-4 py-2 text-sm text-violet-900" role="note">
      這是示範會議：內容是團隊自編的，不是真實會議，可以放心編輯、匯出或刪除。
      {meeting.audio_available ? "音檔是合成的短曲（不是語音），只用來試用播放器與來源跳轉。" : ""}
    </p>
  );
}
