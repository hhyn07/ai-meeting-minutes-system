import { summarizeMeeting } from "../api";
import Slot from "../components/Slot";
import { useResult } from "./ResultContext";
import Section from "./Section";

/**
 * 摘要分頁。完成時依序顯示 result.summary.sections 的區塊（基線：overview 100、keyPoints 200、
 * actions 300、decisions 400；M02 的 openQuestions 用 250）；其他狀態顯示說明。
 */
export default function SummaryTab() {
  const { meeting: m, busy, run, readOnly, health } = useResult();
  const keyMissing = !health.llmConfigured && !health.fakeLlm;

  if (m.status === "transcribed") {
    return (
      <Section title="摘要與待辦">
        <p className="text-sm text-slate-600">這場會議只產生了逐字稿。{readOnly ? "" : "需要的話，可以現在用逐字稿產生摘要、待辦與決議。"}</p>
        {!readOnly && (
          <>
            {keyMissing && <p className="mt-2 text-sm text-red-700">伺服器尚未設定 GEMINI_API_KEY，無法產生摘要。</p>}
            <button type="button" onClick={() => void run(() => summarizeMeeting(m.id), true)} disabled={busy}
              className="mt-3 rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60">產生摘要</button>
          </>
        )}
      </Section>
    );
  }
  // M05：重新生成中（summarizing 且已有摘要）仍顯示既有內容（O-4）；編輯元件只在 done 時覆蓋基線，所以這裡是唯讀版
  const regenerating = m.status === "summarizing" && m.summary != null;
  if (m.status !== "done" && !regenerating) {
    return (
      <Section title="摘要與待辦">
        <p className="text-sm text-slate-600" aria-live="polite">
          {m.status === "failed"
            ? "摘要尚未產生。請先處理上方的失敗原因，再按「重試」。"
            : m.status === "summarizing"
              ? "正在產生摘要、待辦與決議…"
              : "逐字稿完成後才會開始產生摘要。逐字稿出現後就能在「逐字稿」分頁閱讀與下載。"}
        </p>
      </Section>
    );
  }
  return (
    <div className="space-y-5">
      <Slot name="result.summary.sections" props={{ meeting: m }} />
    </div>
  );
}
