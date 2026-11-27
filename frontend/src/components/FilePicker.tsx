import { useRef, useState, type ReactNode } from "react";
import { IconFile, IconUpload } from "./icons";

/** 拖放／點擊選檔區。原生 <input type="file">（sr-only）仍可用鍵盤操作；驗證（格式、大小）由呼叫端負責。 */
export function DropZone({ accept, onFile, title, hint }: {
  accept: string; onFile: (f: File | null) => void; title: string; hint: ReactNode;
}) {
  const [over, setOver] = useState(false);
  return (
    <label
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); onFile(e.dataTransfer.files?.[0] ?? null); }}
      className={`flex cursor-pointer flex-col items-center gap-1 rounded-2xl border-[1.5px] border-dashed px-6 py-12 text-center transition-colors focus-within:border-primary focus-within:ring-4 focus-within:ring-primary/15 ${over ? "border-primary bg-marker-soft" : "border-line-strong bg-white hover:border-primary hover:bg-steel-50"}`}>
      <input type="file" accept={accept} className="sr-only"
        onChange={(e) => { onFile(e.target.files?.[0] ?? null); e.target.value = ""; }} />
      <span className="mb-2 flex h-12 w-12 items-center justify-center rounded-xl bg-marker text-ink"><IconUpload className="h-5 w-5" /></span>
      <span className="font-display text-lg font-extrabold text-ink">{title}</span>
      <span className="text-[13px] text-ink-soft">或 <span className="font-medium text-steel-700 underline underline-offset-2">選擇檔案</span></span>
      <span className="mt-2 text-xs text-ink-soft">{hint}</span>
    </label>
  );
}

/** 已選擇的檔案：名稱、大小、更換、移除。 */
export function FileCard({ file, extra, onReplace, onRemove, accept }: {
  file: File; extra?: ReactNode; accept: string; onReplace: (f: File | null) => void; onRemove: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const size = file.size >= 1024 * 1024 ? `${(file.size / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(file.size / 1024))} KB`;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line-strong bg-white px-4 py-3">
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-marker text-ink"><IconFile className="h-5 w-5" /></span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium text-ink">{file.name}</p>
        <p className="text-[13px] tabular-nums text-ink-soft">已選擇　{size}{extra}</p>
      </div>
      <input ref={input} type="file" accept={accept} className="sr-only" tabIndex={-1} aria-hidden="true"
        onChange={(e) => { onReplace(e.target.files?.[0] ?? null); e.target.value = ""; }} />
      <div className="flex gap-1">
        <button type="button" className="btn-secondary btn-sm" onClick={() => input.current?.click()}>更換檔案</button>
        <button type="button" className="btn-ghost btn-sm" onClick={onRemove}>移除</button>
      </div>
    </div>
  );
}
