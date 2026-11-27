import type { ReactNode } from "react";

interface Props {
  title: string;
  /** 標題下的一行說明（選填） */
  description?: string;
  /** 標題右側的小字（例：待辦完成進度）。放在 <h2> 之外，標題文字保持純粹（測試以標題文字查詢） */
  meta?: ReactNode;
  /** 只給螢幕閱讀器看的標題（版面上由分頁標籤已經說明的區塊，例：逐字稿） */
  hideTitle?: boolean;
  children: ReactNode;
}

/**
 * 結果頁的文件區塊（UI 重構）：不是一張張卡片，而是同一份文件裡以細分隔線分段的章節。
 * 外框（白色「紙面」）由 SummaryTab／TranscriptTab 提供；模組的區塊（result.summary.sections）也用本元件，
 * 標題、間距與分隔線才會一致。必須是 <section> 且標題是 <h2>（ResultPage.test 以 heading 與 closest("section") 查詢）。
 */
export default function Section({ title, description, meta, hideTitle = false, children }: Props) {
  return (
    <section className="border-t border-line py-9 first:border-t-0 first:pt-0 last:pb-0">
      <div className={hideTitle ? "sr-only" : "flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1"}>
        <h2 className="marked font-display text-2xl font-extrabold tracking-tight text-ink">{title}</h2>
        {meta && <span className="text-[13px] tabular-nums text-ink-soft">{meta}</span>}
      </div>
      {description && !hideTitle && <p className="mt-1 text-[13px] text-ink-soft">{description}</p>}
      <div className={hideTitle ? "" : "mt-4"}>{children}</div>
    </section>
  );
}

/** 文件「紙面」：摘要與逐字稿分頁共用的白色外框。 */
export function Paper({ children }: { children: ReactNode }) {
  return <div className="rounded-sm border-x border-b border-line-strong border-t-[6px] border-t-ink bg-white px-5 py-7 sm:px-10 sm:py-10">{children}</div>;
}
