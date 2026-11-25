/** 重新產生的觸發按鈕（含對話框），結果頁標題列與橫幅共用。唯讀（K8）時完全不顯示。 */
import { useState } from "react";
import type { Meeting } from "../../api/types";
import { useResult } from "../../result/ResultContext";
import RegenerateDialog from "./RegenerateDialog";
import { disabledReason } from "./rules";

export function RegenerateTrigger({ meeting, label, className }: { meeting: Meeting; label: string; className: string }) {
  const { processing, busy, readOnly } = useResult();
  const [open, setOpen] = useState(false);
  if (readOnly) return null;
  const reason = disabledReason({ processing, busy });
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} disabled={reason !== null} title={reason ?? ""} className={className}>
        {label}
      </button>
      {open && <RegenerateDialog meeting={meeting} onClose={() => setOpen(false)} />}
    </>
  );
}

/** result.headerActions：done 與重新生成中顯示；處理中停用並說明原因。 */
export function RegenerateButton({ meeting }: { meeting: Meeting }) {
  const { processing } = useResult();
  return (
    <RegenerateTrigger meeting={meeting} label={processing ? "重新產生中…" : "重新產生"}
      className="rounded-md border border-slate-300 px-3 py-2 text-sm hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40" />
  );
}
