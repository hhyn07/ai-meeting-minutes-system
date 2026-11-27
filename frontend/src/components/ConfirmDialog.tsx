import { useId } from "react";
import Modal from "./Modal";

interface Props {
  title: string;
  description: string;
  confirmLabel: string;
  /** danger＝破壞性操作（刪除）；預設為一般確認 */
  tone?: "default" | "danger";
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}

/** 刪除會議、刪除音檔等不可復原操作的確認對話框（取代 window.confirm，外觀與其他對話框一致）。 */
export default function ConfirmDialog({ title, description, confirmLabel, tone = "default", busy = false, onConfirm, onClose }: Props) {
  const id = useId();
  return (
    <Modal labelledBy={`${id}-t`} describedBy={`${id}-d`} onClose={onClose}>
      <h2 id={`${id}-t`} className="font-display text-xl font-extrabold tracking-tight">{title}</h2>
      <p id={`${id}-d`} className="mt-2 text-sm leading-6 text-ink-soft">{description}</p>
      <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <button type="button" onClick={onClose} className="btn-secondary">取消</button>
        <button type="button" onClick={onConfirm} disabled={busy}
          className={tone === "danger" ? "btn border-bad-dot bg-bad-dot text-white hover:bg-bad-text" : "btn-primary"}>{confirmLabel}</button>
      </div>
    </Modal>
  );
}
