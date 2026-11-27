/** 「新增重點」「新增決議」用的小表單：按鈕展開一個輸入框；Enter 新增、Esc 取消；失敗時保留草稿。 */
import { useEffect, useRef, useState } from "react";
import { IconPlus } from "../../components/icons";
import { btn, btnPrimary, inputCls } from "./Badges";
import type { Check } from "./rules";

interface Props {
  /** 按鈕與輸入框的名稱（例：「重點」→ 按鈕「新增重點」、輸入框 aria-label「新增重點」） */
  noun: string;
  check: (raw: string) => Check;
  onAdd: (value: string) => Promise<boolean>;
  disabled?: boolean;
  disabledReason?: string | null;
  /** 已達上限時停用並說明 */
  limitReason?: string | null;
}

export default function AddText({ noun, check, onAdd, disabled = false, disabledReason, limitReason }: Props) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);
  useEffect(() => {
    if (open) input.current?.focus(); else if (wasOpen.current) trigger.current?.focus();
    wasOpen.current = open;
  }, [open]);

  const close = () => { setOpen(false); setDraft(""); setError(null); };
  const submit = async () => {
    if (saving) return;
    const c = check(draft);
    if (!c.ok) { setError(c.error); return; }
    setSaving(true);
    const ok = await onAdd(c.value);
    setSaving(false);
    if (ok) close(); else setError("新增失敗，內容已保留，可再試一次");
  };

  if (!open) {
    const off = disabled || Boolean(limitReason);
    return (
      <button type="button" ref={trigger} onClick={() => setOpen(true)} disabled={off}
        title={off ? (disabledReason ?? limitReason ?? undefined) : undefined} className="btn-ghost btn-sm mt-3 -ml-2.5"><IconPlus className="h-3.5 w-3.5" />新增{noun}</button>
    );
  }
  return (
    <div className="mt-3 flex max-w-[42rem] flex-col gap-2 rounded-md border border-steel-300 bg-steel-50/70 p-2.5">
      <input ref={input} type="text" value={draft} aria-label={`新增${noun}`} disabled={saving} className={inputCls}
        aria-invalid={error ? true : undefined}
        onChange={(e) => { setDraft(e.target.value); setError(null); }}
        onKeyDown={(e) => {
          if (e.key === "Escape") { e.preventDefault(); close(); }
          else if (e.key === "Enter") { e.preventDefault(); void submit(); }
        }} />
      <span className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => void submit()} disabled={saving} className={btnPrimary}>{saving ? "新增中…" : "新增"}</button>
        <button type="button" onClick={close} disabled={saving} className={btn}>取消</button>
      </span>
      {error && <span role="alert" className="text-sm text-bad-text">{error}</span>}
    </div>
  );
}
