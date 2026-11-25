/** M05 的三種橫幅（result.banner）：重新生成中、重新生成失敗、摘要可能過時。 */
import type { Meeting } from "../../api/types";
import { RegenerateTrigger } from "./Regenerate";
import { failureOf, formatGeneratedAt } from "./rules";

/** 重新生成中：覆蓋基線的進度框（同 id "status"），下方仍顯示既有內容（唯讀）。 */
export function RegeneratingBanner() {
  return (
    <div className="rounded-lg border border-indigo-200 bg-indigo-50 p-5 text-sm text-indigo-900" role="status" aria-live="polite">
      <p className="font-medium">重新產生中…</p>
      <p className="mt-1">下方是目前的內容，期間唯讀；完成後會自動更新。若失敗，原內容不會變動。</p>
    </div>
  );
}

/** 重新生成失敗：狀態是 done，原內容完全沒變，error_message 是原因（K7）。 */
export function FailureBanner({ meeting }: { meeting: Meeting }) {
  const reason = failureOf(meeting);
  if (reason === null) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
      <p className="break-words">重新產生失敗，原內容未變動：{reason}</p>
      <RegenerateTrigger meeting={meeting} label="再試一次"
        className="rounded-md border border-red-300 bg-white px-3 py-1.5 text-sm text-red-700 hover:bg-red-100 disabled:opacity-40" />
    </div>
  );
}

/** 摘要可能過時：逐字稿在摘要產生後被修改過。 */
export function StaleBanner({ meeting }: { meeting: Meeting }) {
  const at = formatGeneratedAt(meeting.generated_at);
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-amber-50 px-4 py-3 text-sm text-amber-900" role="note">
      <p>逐字稿在摘要產生之後被修改過，摘要與待辦可能已過時{at ? `（摘要產生於 ${at}）` : ""}。</p>
      <RegenerateTrigger meeting={meeting} label="依最新逐字稿重新產生"
        className="rounded-md border border-amber-300 bg-white px-3 py-1.5 text-sm hover:bg-amber-100 disabled:opacity-40" />
    </div>
  );
}
