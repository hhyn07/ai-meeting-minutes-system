import type { Status } from "../api";

export const STATUS_LABEL: Record<Status, string> = {
  queued: "排隊中",
  transcribing: "轉寫中",
  summarizing: "摘要中",
  transcribed: "逐字稿完成",
  done: "完成",
  failed: "失敗",
};
const STYLE: Record<Status, string> = {
  queued: "bg-slate-100 text-slate-700",
  transcribing: "bg-indigo-100 text-indigo-700",
  summarizing: "bg-indigo-100 text-indigo-700",
  transcribed: "bg-sky-100 text-sky-800",
  done: "bg-green-100 text-green-700",
  failed: "bg-red-100 text-red-700",
};

export const isProcessing = (s: Status) => s === "queued" || s === "transcribing" || s === "summarizing";

export default function StatusBadge({ status }: { status: Status }) {
  return <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${STYLE[status]}`}>{STATUS_LABEL[status]}</span>;
}
