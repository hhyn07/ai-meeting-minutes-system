import type { Stage, Status } from "../api";
import { IconAlert, IconCheck } from "./icons";

interface Props {
  status: Status;
  failedStage: Stage | null;
  inputType: "audio" | "transcript";
  wantSummary: boolean;
  chunksDone: number;
  chunksTotal: number;
}

/** 處理進度：排隊 → 轉寫（音檔才有）→ 摘要（有要求才有）→ 完成。階段邏輯與 v0.3 相同，只換外觀。 */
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
    <ol className="flex items-start" aria-label="處理進度">
      {steps.map((s, i) => {
        const failedHere = status === "failed" && i === current;
        const done = i < current || finished;
        const active = i === current && !finished && status !== "failed";
        const circle = failedHere
          ? "border-bad-dot bg-bad-dot text-white"
          : done
            ? "border-primary bg-primary text-white"
            : active
              ? "border-proc-dot bg-white"
              : "border-line-strong bg-white";
        const partial = s.key === "transcribing" && chunksTotal > 1 && (active || failedHere) ? `（${chunksDone}/${chunksTotal}）` : "";
        return (
          <li key={s.key} className="flex flex-1 items-start last:flex-none" aria-current={active ? "step" : undefined}>
            <div className="flex w-16 flex-col items-center gap-1.5 sm:w-20">
              <span className={`flex h-6 w-6 items-center justify-center rounded-full border-2 ${circle}`}>
                {failedHere ? <IconAlert className="h-3.5 w-3.5" /> : done ? <IconCheck className="h-3.5 w-3.5" />
                  : active ? <span className="h-2 w-2 animate-softpulse rounded-full bg-proc-dot" /> : null}
              </span>
              <span className={`text-center text-xs leading-4 ${failedHere ? "font-medium text-bad-text" : active ? "font-medium text-ink" : done ? "text-ink-soft" : "text-ink-faint"}`}>
                {s.label}{partial}
              </span>
            </div>
            {i < steps.length - 1 && (
              <span aria-hidden="true" className={`mt-3 h-0.5 min-w-4 flex-1 rounded ${i < current || finished ? "bg-primary" : "bg-line"}`} />
            )}
          </li>
        );
      })}
    </ol>
  );
}
