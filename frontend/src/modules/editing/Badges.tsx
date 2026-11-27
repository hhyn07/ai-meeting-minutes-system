/** M04 共用的小元件：鎖定、新項目、手動新增、停用原因、錯誤訊息。文字一律以純文字渲染（不使用 dangerouslySetInnerHTML）。 */
import Banner from "../../components/Banner";
import { IconLock } from "../../components/icons";

export const LOCK_HINT = "人工修改，重新產生時會保留";

/** 已修改（K4 鎖定）：小圖示加文字「已修改」，不只靠圖示或顏色傳達；低調的中性標籤，不用警示色。 */
export function LockBadge() {
  return (
    <span className="badge-neutral ml-2 gap-1 px-2 py-0 align-middle text-[11px] leading-5" title={LOCK_HINT} data-testid="lock-badge">
      <IconLock className="h-3 w-3" />已修改
      <span className="sr-only">{LOCK_HINT}</span>
    </span>
  );
}

/** 重新產生時新增的項目（K4 is_new）：柔和藍灰標籤，編輯、勾選或確認後消失。 */
export function NewBadge() {
  return (
    <span className="badge-proc ml-2 px-2 py-0 align-middle text-[11px] leading-5" data-testid="new-badge"
      title="重新產生時新增的項目，編輯、勾選或確認後會消失">新產生</span>
  );
}

/** 手動新增的項目沒有來源，顯示「手動新增」而不是「來源未確認」（K5）。 */
export function ManualLabel() {
  return <span className="inline-flex rounded border border-line bg-canvas px-1.5 py-px text-xs text-ink-soft" data-testid="manual-label">手動新增</span>;
}

export function DisabledNote({ reason }: { reason: string | null }) {
  return reason ? <p className="mb-3 text-[13px] text-ink-soft" role="note">{reason}</p> : null;
}

export function ErrorAlert({ message }: { message: string | null }) {
  return message ? <Banner tone="danger" role="alert" className="mb-3">{message}</Banner> : null;
}

// 按鈕樣式（沿用 UI 重構設計系統）。就地編輯的「編輯」「刪除」是圖示按鈕：平常淡出、游標移到該項目（父層需有 group）
// 或鍵盤聚焦時浮現；觸控裝置（沒有 hover）一律顯示。名稱由 aria-label 提供，測試以名稱查詢。
export const btn = "btn-secondary btn-sm";
export const btnPrimary = "btn-primary btn-sm";
const reveal = "opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100";
export const iconEdit = `btn-icon h-7 w-7 align-middle ${reveal}`;
export const iconDelete = `btn-icon h-7 w-7 align-middle hover:bg-bad-bg hover:text-bad-text ${reveal}`;
export const btnDanger = "btn-danger btn-sm";
export const inputCls = "field field-sm";
