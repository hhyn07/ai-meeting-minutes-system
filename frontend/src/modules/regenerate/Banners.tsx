/** M05 的三種橫幅（result.banner）：重新生成中、重新生成失敗、摘要可能過時。 */
import Banner from "../../components/Banner";
import type { Meeting } from "../../api/types";
import { RegenerateTrigger } from "./Regenerate";
import { failureOf, formatGeneratedAt } from "./rules";

/** 重新生成中：覆蓋基線的進度框（同 id "status"），下方仍顯示既有內容（唯讀）。頁面上唯一的 role=status。 */
export function RegeneratingBanner() {
  return (
    <Banner tone="proc" role="status" aria-live="polite" title="重新產生中…">
      下方是目前的內容，期間唯讀；完成後會自動更新。若失敗，原內容不會變動。
    </Banner>
  );
}

/** 重新生成失敗：狀態是 done，原內容完全沒變，error_message 是原因（K7）。原因收在「查看詳細原因」。 */
export function FailureBanner({ meeting }: { meeting: Meeting }) {
  const reason = failureOf(meeting);
  if (reason === null) return null;
  return (
    <Banner tone="danger" role="alert"
      actions={<RegenerateTrigger meeting={meeting} label="再試一次" className="btn-secondary btn-sm" />}>
      <p className="font-semibold">重新產生失敗，原內容未變動。</p>
      <p className="mt-0.5">你可以稍後再試一次。</p>
      <details className="mt-1.5 text-xs">
        <summary className="cursor-pointer select-none font-medium">查看詳細原因</summary>
        <p className="mt-1 break-words">{reason}</p>
      </details>
    </Banner>
  );
}

/** 摘要可能過時：逐字稿在摘要產生後被修改過。 */
export function StaleBanner({ meeting }: { meeting: Meeting }) {
  const at = formatGeneratedAt(meeting.generated_at);
  return (
    <Banner tone="warn" role="note"
      actions={<RegenerateTrigger meeting={meeting} label="依最新逐字稿重新產生" className="btn-secondary btn-sm" />}>
      <p>逐字稿在摘要產生之後被修改過，摘要與待辦可能已過時{at ? `（摘要產生於 ${at}）` : ""}。</p>
    </Banner>
  );
}
