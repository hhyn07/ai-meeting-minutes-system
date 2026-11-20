import { deleteAudio } from "../api";
import TranscriptPanel from "../components/TranscriptPanel";
import { useResult } from "./ResultContext";
import Section from "./Section";

/** 逐字稿分頁：句列經 result.transcript.row、工具列經 result.transcript.toolbar（見 TranscriptPanel）。 */
export default function TranscriptTab() {
  const { meeting: m, busy, run, processing, readOnly, patchMeeting } = useResult();

  const onDeleteAudio = () => {
    if (!window.confirm("確定要刪除音檔嗎？逐字稿與摘要不受影響，但之後無法重新轉寫。")) return;
    void run(async () => {
      await deleteAudio(m.id);
      patchMeeting((cur) => ({ ...cur, audio_available: false }));
    });
  };

  return (
    <Section title="逐字稿">
      <TranscriptPanel />
      {!readOnly && m.audio_available && (m.transcript_complete || m.input_type === "transcript") && !processing && (
        <p className="mt-4 border-t pt-3 text-xs text-slate-500">
          本機仍保留音檔。<button type="button" onClick={onDeleteAudio} disabled={busy} className="text-red-700 underline disabled:opacity-50">刪除音檔</button>
          （逐字稿與摘要不受影響）
        </p>
      )}
    </Section>
  );
}
