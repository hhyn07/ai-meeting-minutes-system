import type { Status } from "../api";

export const STATUS_LABEL: Record<Status, string> = {
  queued: "排隊中",
  transcribing: "轉寫中",
  summarizing: "摘要中",
  transcribed: "逐字稿完成",
  done: "完成",
  failed: "失敗",
};

/** 狀態 → 色調（全部低飽和）。處理中的三種狀態圓點會緩慢呼吸，其餘靜態。 */
const TONE: Record<Status, { badge: string; dot: string }> = {
  queued: { badge: "badge-neutral", dot: "bg-ink-faint" },
  transcribing: { badge: "badge-proc", dot: "bg-proc-dot" },
  summarizing: { badge: "badge-proc", dot: "bg-proc-dot" },
  transcribed: { badge: "badge-neutral", dot: "bg-steel-500" },
  done: { badge: "badge-ok", dot: "bg-ok-dot" },
  failed: { badge: "badge-bad", dot: "bg-bad-dot" },
};

export const isProcessing = (s: Status) => s === "queued" || s === "transcribing" || s === "summarizing";

/** 注意：不加 role="status"——頁面上的 role=status 保留給「重新產生中」橫幅（Regenerate.test 以它判斷）。 */
export default function StatusBadge({ status }: { status: Status }) {
  const t = TONE[status];
  return (
    <span className={t.badge}>
      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${t.dot} ${isProcessing(status) && status !== "queued" ? "animate-softpulse" : ""}`} />
      {STATUS_LABEL[status]}
    </span>
  );
}
