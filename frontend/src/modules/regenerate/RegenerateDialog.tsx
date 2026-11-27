/** 重新產生的確認對話框：說明會保留什麼；概要或重點被人工改過時，才提供「一併重寫」選項（預設不勾）。 */
import { useState } from "react";
import type { Meeting } from "../../api/types";
import Modal from "../../components/Modal";
import { useResult } from "../../result/ResultContext";
import { regenerateMeeting } from "./api";
import { KEPT_ITEMS, REWRITE_WARNING } from "./rules";

export default function RegenerateDialog({ meeting, onClose }: { meeting: Meeting; onClose: () => void }) {
  const { busy, run, health } = useResult();
  const [rewrite, setRewrite] = useState(false);
  const humanSummary = meeting.summary?.edited_by_user === true;
  const keyMissing = !health.llmConfigured && !health.fakeLlm;

  const submit = async () => {
    await run(() => regenerateMeeting(meeting.id, humanSummary && rewrite), true);   // 失敗時由結果頁顯示 role="alert"
    onClose();
  };

  // 焦點管理、Esc、Tab 循環、點背景關閉都在 Modal（行為與 M05 相同）；第一個可聚焦元素必須是「取消」
  return (
    <Modal labelledBy="regen-title" describedBy="regen-desc" onClose={onClose}>
      <h2 id="regen-title" className="text-lg font-semibold tracking-tight">重新產生摘要、待辦與決議？</h2>
      <div id="regen-desc" className="mt-3 space-y-2 text-sm leading-6 text-ink-soft">
        <p>會用目前的逐字稿重新分析。以下內容一定會保留：</p>
        <ul className="list-disc space-y-0.5 pl-5 text-ink">
          {KEPT_ITEMS.map((t) => <li key={t}>{t}</li>)}
        </ul>
        <p>新出現的項目會標示「新產生」，沒有人工修改過的舊項目可能被更新或移除。重新產生期間畫面是唯讀的。</p>
      </div>
      {humanSummary && (
        <label className="mt-4 flex items-start gap-3 rounded-md border bg-canvas px-3 py-3 text-sm">
          <input type="checkbox" checked={rewrite} onChange={(e) => setRewrite(e.target.checked)} className="check mt-0.5" />
          <span className="font-medium">
            一併重寫摘要與重點
            <span className="mt-0.5 block text-xs font-normal text-warn-text">{REWRITE_WARNING}</span>
          </span>
        </label>
      )}
      {keyMissing && <p className="mt-4 text-sm text-bad-text">伺服器尚未設定 GEMINI_API_KEY，重新產生會失敗（原內容不會變動）。</p>}
      <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <button type="button" onClick={onClose} className="btn-secondary">取消</button>
        <button type="button" onClick={() => void submit()} disabled={busy} className="btn-primary">開始重新產生</button>
      </div>
    </Modal>
  );
}
