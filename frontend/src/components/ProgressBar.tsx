import type { Status } from "../api";

const STEPS: { key: Status; label: string }[] = [
  { key: "queued", label: "排隊中" },
  { key: "transcribing", label: "轉寫中" },
  { key: "summarizing", label: "摘要中" },
  { key: "done", label: "完成" },
];

interface Props {
  status: Status;
  failedStage: "transcribing" | "summarizing" | null;
}

export default function ProgressBar({ status, failedStage }: Props) {
  // failed 時以失敗階段為目前位置
  const current = STEPS.findIndex((s) => s.key === (status === "failed" ? (failedStage ?? "transcribing") : status));
  return (
    <ol className="flex items-center" aria-label="處理進度">
      {STEPS.map((s, i) => {
        const failedHere = status === "failed" && i === current;
        const done = i < current || status === "done";
        const active = i === current && status !== "done" && status !== "failed";
        const circle = failedHere
          ? "bg-red-600 text-white"
          : done
            ? "bg-indigo-600 text-white"
            : active
              ? "bg-indigo-100 text-indigo-700 ring-2 ring-indigo-500"
              : "bg-slate-200 text-slate-500";
        return (
          <li key={s.key} className="flex flex-1 items-center last:flex-none">
            <div className="flex flex-col items-center gap-1">
              <span className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-medium ${circle} ${active ? "animate-pulse" : ""}`}>
                {failedHere ? "!" : done ? "✓" : i + 1}
              </span>
              <span className={`text-xs ${failedHere ? "text-red-600" : active ? "font-medium text-indigo-700" : "text-slate-500"}`}>
                {s.label}
              </span>
            </div>
            {i < STEPS.length - 1 && (
              <span className={`mx-2 mb-5 h-0.5 flex-1 ${i < current || status === "done" ? "bg-indigo-600" : "bg-slate-200"}`} />
            )}
          </li>
        );
      })}
    </ol>
  );
}
