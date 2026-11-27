/**
 * 就地編輯的文字（概要、重點、決議）。顯示模式在文字後面有「編輯」圖示按鈕（父層加 group 才會在 hover 時浮現）；編輯模式：
 * Enter（多行為 Ctrl／⌘＋Enter）儲存、Esc 取消；內容沒變就直接關閉、不送請求；驗證失敗在欄位旁顯示 role="alert"。
 * 儲存失敗（onSave 回傳 false）時保持編輯狀態與草稿，讓使用者修改後再試。
 * 全程可用鍵盤操作；結束編輯後焦點回到「編輯」按鈕。
 */
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { IconPencil } from "../../components/icons";
import { btn, btnPrimary, iconEdit, inputCls } from "./Badges";
import type { Check } from "./rules";

export interface EditableTextProps {
  value: string;
  /** 給螢幕閱讀器與按鈕用的名稱（例：「概要」「重點 2」） */
  label: string;
  check: (raw: string) => Check;
  /** 回傳 true＝已儲存（關閉編輯）；false＝失敗（保持編輯，錯誤由呼叫端顯示） */
  onSave: (value: string) => Promise<boolean>;
  multiline?: boolean;
  disabled?: boolean;
  disabledReason?: string | null;
  /** 顯示模式的內容；省略時顯示純文字 value */
  children?: ReactNode;
}

export default function EditableText({ value, label, check, onSave, multiline = false, disabled = false,
  disabledReason, children }: EditableTextProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const editBtn = useRef<HTMLButtonElement>(null);
  const field = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
  const wasEditing = useRef(false);
  const errId = useId();

  useEffect(() => {
    if (editing) field.current?.focus();
    else if (wasEditing.current) editBtn.current?.focus();
    wasEditing.current = editing;
  }, [editing]);

  const start = () => { setDraft(value); setError(null); setEditing(true); };
  const cancel = () => { setEditing(false); setError(null); };
  const save = async () => {
    if (saving) return;
    const c = check(draft);
    if (!c.ok) { setError(c.error); return; }
    if (c.value === value) { cancel(); return; }     // 沒變：不送請求
    setSaving(true);
    const ok = await onSave(c.value);
    setSaving(false);
    if (ok) cancel(); else setError("儲存失敗，內容已保留，可修改後再試一次");
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Escape") { e.preventDefault(); cancel(); }
    else if (e.key === "Enter" && (!multiline || e.ctrlKey || e.metaKey)) { e.preventDefault(); void save(); }
  };

  if (!editing) {
    return (
      <>
        {children ?? value}{" "}
        <button type="button" ref={editBtn} onClick={start} disabled={disabled} title={disabled ? disabledReason ?? undefined : undefined}
          aria-label={`編輯${label}`} className={iconEdit}><IconPencil className="h-3.5 w-3.5" /></button>
      </>
    );
  }
  const common = {
    ref: field, value: draft, "aria-label": label, "aria-invalid": error ? true : undefined,
    "aria-describedby": error ? errId : undefined, disabled: saving, className: inputCls, onKeyDown: onKey,
  } as const;
  return (
    <span className="flex w-full flex-col gap-2 rounded-md border border-steel-300 bg-steel-50/70 p-2.5 text-[15px] leading-6">
      {multiline
        ? <textarea {...common} rows={5} onChange={(e) => { setDraft(e.target.value); setError(null); }} />
        : <input {...common} type="text" onChange={(e) => { setDraft(e.target.value); setError(null); }} />}
      <span className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={() => void save()} disabled={saving} className={btnPrimary}>{saving ? "儲存中…" : "儲存"}</button>
        <button type="button" onClick={cancel} disabled={saving} className={btn}>取消</button>
        <span className="ml-auto text-xs text-ink-soft">
          <span className="font-medium text-steel-700">編輯中</span>
          {"　"}{multiline ? "Ctrl／⌘＋Enter 儲存，Esc 取消" : "Enter 儲存，Esc 取消"}
        </span>
      </span>
      {error && <span id={errId} role="alert" className="text-sm text-bad-text">{error}</span>}
    </span>
  );
}
