/** 重新產生的確認對話框：說明會保留什麼；概要或重點被人工改過時，才提供「一併重寫」選項（預設不勾）。 */
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import type { Meeting } from "../../api/types";
import { useResult } from "../../result/ResultContext";
import { regenerateMeeting } from "./api";
import { KEPT_ITEMS, REWRITE_WARNING } from "./rules";

const FOCUSABLE = "button:not([disabled]), input:not([disabled])";

export default function RegenerateDialog({ meeting, onClose }: { meeting: Meeting; onClose: () => void }) {
  const { busy, run, health } = useResult();
  const [rewrite, setRewrite] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const humanSummary = meeting.summary?.edited_by_user === true;
  const keyMissing = !health.llmConfigured && !health.fakeLlm;

  // 開啟時把焦點移進對話框，關閉時還給原本的按鈕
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

  const submit = async () => {
    await run(() => regenerateMeeting(meeting.id, humanSummary && rewrite), true);   // 失敗時由結果頁顯示 role="alert"
    onClose();
  };

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 p-4"
      onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-labelledby="regen-title" aria-describedby="regen-desc"
        tabIndex={-1} onKeyDown={onKeyDown}
        className="w-full max-w-md space-y-4 rounded-lg bg-white p-6 shadow-xl outline-none">
        <h2 id="regen-title" className="text-lg font-semibold">重新產生摘要、待辦與決議？</h2>
        <div id="regen-desc" className="space-y-2 text-sm text-slate-700">
          <p>會用目前的逐字稿重新分析。以下內容一定會保留：</p>
          <ul className="list-disc space-y-0.5 pl-5">
            {KEPT_ITEMS.map((t) => <li key={t}>{t}</li>)}
          </ul>
          <p>新出現的項目會標示「新」，沒有人工修改過的舊項目可能被更新或移除。重新產生期間畫面是唯讀的。</p>
        </div>
        {humanSummary && (
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={rewrite} onChange={(e) => setRewrite(e.target.checked)} className="mt-1" />
            <span>
              一併重寫摘要與重點
              <span className="block text-xs text-amber-700">{REWRITE_WARNING}</span>
            </span>
          </label>
        )}
        {keyMissing && <p className="text-sm text-red-700">伺服器尚未設定 GEMINI_API_KEY，重新產生會失敗（原內容不會變動）。</p>}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose}
            className="rounded-md border border-slate-300 px-4 py-2 text-sm hover:bg-slate-50">取消</button>
          <button type="button" onClick={() => void submit()} disabled={busy}
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60">開始重新產生</button>
        </div>
      </div>
    </div>
  );
}
