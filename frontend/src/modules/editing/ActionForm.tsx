/** 待辦的編輯／新增表單（負責人、事項、期限）。Enter 送出、Esc 取消；驗證失敗在欄位旁顯示 role="alert"。 */
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { ActionFields } from "./api";
import { btn, btnPrimary, inputCls } from "./Badges";
import { checkDue, checkOwner, checkTask, UNASSIGNED } from "./rules";

interface Props {
  initial: { owner: string; task: string; due: string | null };
  submitLabel: string;
  /** 回傳 true＝成功（呼叫端關閉表單）；false＝失敗（保持開啟與草稿） */
  onSubmit: (fields: ActionFields) => Promise<boolean>;
  onCancel: () => void;
}

export default function ActionForm({ initial, submitLabel, onSubmit, onCancel }: Props) {
  const [owner, setOwner] = useState(initial.owner === UNASSIGNED ? "" : initial.owner);
  const [task, setTask] = useState(initial.task);
  const [due, setDue] = useState(initial.due ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => { first.current?.focus(); }, []);

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (saving) return;
    const t = checkTask(task), o = checkOwner(owner), d = checkDue(due);
    if (!t.ok) return setError(t.error);
    if (!o.ok) return setError(o.error);
    if (!d.ok) return setError(d.error);
    setSaving(true);
    const ok = await onSubmit({ task: t.value, owner: o.value, due: d.value });
    setSaving(false);
    if (!ok) setError("儲存失敗，內容已保留，可修改後再試一次");
  };
  const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { e.preventDefault(); onCancel(); } };
  const clear = () => setError(null);

  return (
    <form onSubmit={(e) => void submit(e)} onKeyDown={onKey} className="grid gap-3 sm:grid-cols-[8.5rem_minmax(0,1fr)_8.5rem]" aria-label={submitLabel}>
      <label className="label mb-0">負責人
        <input ref={first} value={owner} onChange={(e) => { setOwner(e.target.value); clear(); }} placeholder={UNASSIGNED}
          aria-label="負責人" disabled={saving} className={`${inputCls} mt-1.5 font-normal`} />
      </label>
      <label className="label mb-0">事項
        <input value={task} onChange={(e) => { setTask(e.target.value); clear(); }} aria-label="事項" disabled={saving}
          aria-invalid={error && !task.trim() ? true : undefined} className={`${inputCls} mt-1.5 font-normal`} />
      </label>
      <label className="label mb-0">期限
        <input value={due} onChange={(e) => { setDue(e.target.value); clear(); }} placeholder="例：下週五" aria-label="期限"
          disabled={saving} className={`${inputCls} mt-1.5 font-normal`} />
      </label>
      {error && <p role="alert" className="text-sm text-bad-text sm:col-span-3">{error}</p>}
      <span className="flex flex-wrap items-center gap-2 sm:col-span-3">
        <button type="submit" disabled={saving} className={btnPrimary}>{saving ? "儲存中…" : submitLabel}</button>
        <button type="button" onClick={onCancel} disabled={saving} className={btn}>取消</button>
        <span className="ml-auto text-xs text-ink-soft"><span className="font-medium text-steel-700">編輯中</span>{"　"}Enter 送出，Esc 取消</span>
      </span>
    </form>
  );
}
