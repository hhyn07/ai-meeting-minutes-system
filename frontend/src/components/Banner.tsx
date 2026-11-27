import type { HTMLAttributes, ReactNode } from "react";
import { IconAlert, IconCheck, IconInfo } from "./icons";

export type Tone = "info" | "warn" | "danger" | "success" | "proc";

const TONE: Record<Tone, { box: string; icon: string; Icon: typeof IconInfo }> = {
  info: { box: "border-line bg-white text-ink", icon: "text-steel-600", Icon: IconInfo },
  proc: { box: "border-proc-border bg-proc-bg text-proc-text", icon: "text-proc-dot", Icon: IconInfo },
  warn: { box: "border-warn-border bg-warn-bg text-warn-text", icon: "text-warn-dot", Icon: IconAlert },
  danger: { box: "border-bad-border bg-bad-bg text-bad-text", icon: "text-bad-dot", Icon: IconAlert },
  success: { box: "border-ok-border bg-ok-bg text-ok-text", icon: "text-ok-dot", Icon: IconCheck },
};

interface Props extends Omit<HTMLAttributes<HTMLDivElement>, "title"> {
  tone?: Tone;
  /** 粗體標題（選填）。標題與內文是兩個元素，內文單獨成一個節點。 */
  title?: ReactNode;
  /** 右側（窄螢幕在下方）的操作按鈕 */
  actions?: ReactNode;
}

/**
 * 統一的提示區塊（狀態、驗證、錯誤、示範）。role 由呼叫端指定（note／status／alert），
 * 本元件不自行加 role，避免畫面上多出不預期的 live region。
 */
export default function Banner({ tone = "info", title, actions, children, className = "", ...rest }: Props) {
  const t = TONE[tone];
  return (
    <div {...rest} className={`flex flex-wrap items-start gap-x-3 gap-y-2 rounded-lg border px-4 py-3 text-sm leading-6 ${t.box} ${className}`}>
      <t.Icon className={`mt-0.5 h-[18px] w-[18px] shrink-0 ${t.icon}`} />
      <div className="min-w-[12rem] flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children !== undefined && children !== null && <div className={title ? "mt-0.5" : ""}>{children}</div>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
