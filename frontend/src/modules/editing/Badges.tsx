/** M04 共用的小元件：鎖定、新項目、手動新增、停用原因、錯誤訊息。文字一律以純文字渲染（不使用 dangerouslySetInnerHTML）。 */
export const LOCK_HINT = "人工修改，重新產生時會保留";

/** 鎖定（K4）：圖示加文字，不只靠圖示或顏色傳達。 */
export function LockBadge() {
  return (
    <span className="ml-1 inline-flex items-center text-xs text-slate-500" title={LOCK_HINT} data-testid="lock-badge">
      <span aria-hidden="true">🔒</span>
      <span className="sr-only">{LOCK_HINT}</span>
    </span>
  );
}

export function NewBadge() {
  return (
    <span className="ml-1 rounded bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-800" data-testid="new-badge"
      title="重新產生時新增的項目，編輯、勾選或確認後會消失">新</span>
  );
}

/** 手動新增的項目沒有來源，顯示「手動新增」而不是「來源未確認」（K5）。 */
export function ManualLabel() {
  return <span className="text-xs text-slate-600" data-testid="manual-label">手動新增</span>;
}

export function DisabledNote({ reason }: { reason: string | null }) {
  return reason ? <p className="mb-2 text-xs text-slate-500" role="note">{reason}</p> : null;
}

export function ErrorAlert({ message }: { message: string | null }) {
  return message ? <p className="mb-2 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">{message}</p> : null;
}

export const btn = "rounded border border-slate-300 px-2 py-0.5 text-xs hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40";
export const btnPrimary = "rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-60";
export const btnDanger = "rounded border border-red-200 px-2 py-0.5 text-xs text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40";
export const inputCls = "w-full rounded border border-slate-300 px-2 py-1 text-sm aria-[invalid=true]:border-red-500";
