/** M06 放進各槽位的元件。 */
import type { MeetingListItem } from "../../api/types";
import Banner from "../../components/Banner";
import { useResult } from "../../result/ResultContext";
import LoadDemoButton from "./LoadDemoButton";
import { useDemoEnabled } from "./useDemo";

/** list.empty：列表空狀態（還沒有任何會議）。DEMO_MODE 沒開時什麼都不顯示。次要動作，不和「新增會議」搶焦點。 */
export function ListEmptyDemo() {
  const enabled = useDemoEnabled();
  if (!enabled) return null;
  return (
    <div className="mx-auto mt-8 max-w-md border-t pt-6">
      <p className="text-sm text-ink-soft">想先看看效果？不需要上傳音檔，也不需要金鑰。</p>
      <div className="mt-3"><LoadDemoButton /></div>
    </div>
  );
}

/** new.options：新增頁（在表單內）。次要按鈕，與主要的「送出」明確區隔。 */
export function NewOptionsDemo() {
  const enabled = useDemoEnabled();
  if (!enabled) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t pt-4">
      <LoadDemoButton />
      <span className="hint max-w-md">一鍵載入一場內建的自編會議（逐字稿、摘要、待辦、決議與音檔），不呼叫 AI。</span>
    </div>
  );
}

/** list.rowBadges：標示示範會議。 */
export function DemoBadge({ meeting }: { meeting: MeetingListItem }) {
  return (
    <span className="badge-neutral" title="內建的示範資料，不是真實會議" data-testid={`demo-badge-${meeting.id}`}>
      示範
    </span>
  );
}

/** result.banner：說明這是示範資料（音檔是合成音，不是語音）。內文是單一文字節點（Demo.test 以它查詢）。 */
export function DemoBanner() {
  const { meeting } = useResult();
  return (
    <Banner tone="info" role="note">
      {"這是示範會議：內容是團隊自編的，不是真實會議，可以放心編輯、匯出或刪除。"}
      {meeting.audio_available ? "音檔是合成的短曲（不是語音），只用來試用播放器與來源跳轉。" : ""}
    </Banner>
  );
}
