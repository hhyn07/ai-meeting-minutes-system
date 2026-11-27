import { useState } from "react";
import { deleteAudio } from "../api";
import ConfirmDialog from "../components/ConfirmDialog";
import TranscriptPanel from "../components/TranscriptPanel";
import { useResult } from "./ResultContext";
import Section, { Paper } from "./Section";

/** 逐字稿分頁：句列經 result.transcript.row、工具列經 result.transcript.toolbar（見 TranscriptPanel）。 */
export default function TranscriptTab() {
  const { meeting: m, busy, run, processing, readOnly, patchMeeting } = useResult();
  const [confirmAudio, setConfirmAudio] = useState(false);

  const onDeleteAudio = () => {
    setConfirmAudio(false);
    void run(async () => {
      await deleteAudio(m.id);
      patchMeeting((cur) => ({ ...cur, audio_available: false }));
    });
  };

  return (
    <Paper>
      <Section title="逐字稿" hideTitle>
        <TranscriptPanel />
        {!readOnly && m.audio_available && (m.transcript_complete || m.input_type === "transcript") && !processing && (
          <p className="mt-6 flex flex-wrap items-center gap-x-2 border-t pt-4 text-[13px] text-ink-soft">
            本機仍保留音檔，逐字稿與摘要不受影響。
            <button type="button" onClick={() => setConfirmAudio(true)} disabled={busy} className="font-medium text-bad-text underline underline-offset-2 disabled:opacity-50">刪除音檔</button>
          </p>
        )}
      </Section>
      {confirmAudio && (
        <ConfirmDialog tone="danger" title="刪除音檔？" confirmLabel="刪除音檔"
          description="逐字稿與摘要不受影響，但刪除後無法重新轉寫，也無法再從來源播放對應的音檔。"
          onConfirm={onDeleteAudio} onClose={() => setConfirmAudio(false)} />
      )}
    </Paper>
  );
}
