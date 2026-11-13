import type { Stage, Status } from "../api";

interface Props {
  status: Status;
  failedStage: Stage | null;
  inputType: "audio" | "transcript";
  wantSummary: boolean;
  chunksDone: number;
  chunksTotal: number;
}

export default function ProgressBar({ status, failedStage, inputType, wantSummary, chunksDone, chunksTotal }: Props) {
  const steps: { key: Status; label: string }[] = [{ key: "queued", label: "排隊中" }];
  if (inputType === "audio") steps.push({ key: "transcribing", label: "轉寫中" });
  if (wantSummary) steps.push({ key: "summarizing", label: "摘要中" });
  steps.push({ key: "done", label: wantSummary ? "完成" : "逐字稿完成" });

  const effective: Status = status === "transcribed" ? "done" : status === "failed" ? (failedStage ?? "transcribing") : status;
  const found = steps.findIndex((s) => s.key === effective);
  const current = found >= 0 ? found : 0;
  const finished = status === "done" || status === "transcribed";

  return (
    <ol className="flex items-center" aria-label="處理進度">
      {steps.map((s, i) => {
        const failedHere = status === "failed" && i === current;
        const done = i < current || finished;
        const active = i === current && !finished && status !== "failed";
        const circle = failedHere
          ? "bg-red-600 text-white"
          : done
            ? "bg-indigo-600 text-white"
            : active
              ? "bg-indigo-100 text-indigo-700 ring-2 ring-indigo-500"
              : "bg-slate-200 text-slate-500";
        const partial = s.key === "transcribing" && chunksTotal > 1 && (active || failedHere) ? `（${chunksDone}/${chunksTotal}）` : "";
        return (
          <li key={s.key} className="flex flex-1 items-center last:flex-none">
            <div className="flex flex-col items-center gap-1">
              <span className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-medium ${circle} ${active ? "animate-pulse" : ""}`}>
                {failedHere ? "!" : done ? "✓" : i + 1}
              </span>
              <span className={`text-xs ${failedHere ? "text-red-600" : active ? "font-medium text-indigo-700" : "text-slate-500"}`}>
                {s.label}{partial}
              </span>
            </div>
            {i < steps.length - 1 && (
              <span className={`mx-2 mb-5 h-0.5 flex-1 ${i < current || finished ? "bg-indigo-600" : "bg-slate-200"}`} />
            )}
          </li>
        );
      })}
    </ol>
  );
}
