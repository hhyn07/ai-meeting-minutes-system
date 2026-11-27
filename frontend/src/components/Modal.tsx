/**
 * 統一的對話框外殼（UI 重構）。行為自 M05 的 RegenerateDialog 原樣搬出（Regenerate.test 驗證）：
 * - 開啟時焦點移進對話框本身，關閉時還給原本的按鈕
 * - Esc 關閉；Tab／Shift+Tab 在對話框內循環；點背景關閉
 * 第一個可聚焦元素必須是「取消」之類的次要按鈕（不要在內容最前面放關閉鈕）。
 */
import { useEffect, useRef, type KeyboardEvent, type ReactNode } from "react";

const FOCUSABLE = "button:not([disabled]), input:not([disabled])";

interface Props {
  labelledBy: string;
  describedBy?: string;
  onClose: () => void;
  children: ReactNode;
}

export default function Modal({ labelledBy, describedBy, onClose, children }: Props) {
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    box.current?.focus();
    return () => opener?.focus?.();
  }, []);

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key !== "Tab" || !box.current) return;
    const items = Array.from(box.current.querySelectorAll<HTMLElement>(FOCUSABLE));
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === box.current)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-ink/60 sm:items-center sm:p-4"
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-labelledby={labelledBy} aria-describedby={describedBy}
        tabIndex={-1} onKeyDown={onKeyDown}
        className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-t-2xl border-[1.5px] border-ink bg-white p-6 shadow-pop outline-none sm:rounded-2xl">
        {children}
      </div>
    </div>
  );
}
