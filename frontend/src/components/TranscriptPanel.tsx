import { useState } from "react";
import { transcriptUrl } from "../api";
import { transcriptText } from "../format";
import { useResult } from "../result/ResultContext";
import { IconCopy, IconDownload } from "./icons";
import Slot from "./Slot";

/**
 * 逐字稿：一產生就顯示並可下載，不等摘要。轉寫進行中會隨每一段完成而增加。
 * 工具列可由 result.transcript.toolbar 加按鈕；每一句由 result.transcript.row 渲染（覆蓋型，K8）。
 */
export default function TranscriptPanel() {
  const { meeting: m } = useResult();
  const [withTime, setWithTime] = useState(true);
  const [copyMsg, setCopyMsg] = useState<string | null>(null);
  const segs = m.transcript;
  const has = segs.length > 0;
  const time = withTime && m.has_timestamps;

  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(transcriptText(segs, m.has_timestamps, withTime));
      setCopyMsg("已複製");
    } catch {
      setCopyMsg("瀏覽器不允許複製，請改用下載");
    }
    window.setTimeout(() => setCopyMsg(null), 2500);
  };

  let note: string;
  if (m.status === "queued" && !has) note = "排隊中，輪到這場會議後會開始轉寫。";
  else if (m.status === "transcribing")
    note = `轉寫中${m.chunks_total > 1 ? `（已完成 ${m.chunks_done}/${m.chunks_total} 段）` : ""}：下方是目前已轉好的部分，會隨進度自動增加，可以先閱讀或下載。`;
  else if (m.status === "failed" && !m.transcript_complete && has)
    note = "轉寫中斷，以下是已完成的部分。按「重試」會從中斷處接續，不會重頭來過。";
  else if (m.status === "summarizing") note = "逐字稿已完成，可以直接閱讀或下載；摘要還在產生，不需要等待。";
  else if (m.transcript_complete) note = "逐字稿已完成。";
  else note = "";

  const off = "pointer-events-none opacity-45";

  return (
    <div className="space-y-3">
      {note && <p className="text-[15px] text-ink-soft" aria-live="polite">{note}</p>}

      <div className="flex flex-wrap items-center gap-2 border-b pb-3">
        <button type="button" className={`btn-secondary btn-sm ${has ? "" : off}`} disabled={!has} onClick={onCopy}>
          <IconCopy />複製全文
        </button>
        <a className={`btn-secondary btn-sm ${has ? "" : off}`} href={has ? transcriptUrl(m.id, "txt", time) : undefined} download>
          <IconDownload />下載 .txt
        </a>
        <a className={`btn-secondary btn-sm ${has && m.has_timestamps ? "" : off}`}
          href={has && m.has_timestamps ? transcriptUrl(m.id, "srt") : undefined}
          download title={m.has_timestamps ? "" : "這份逐字稿沒有時間戳記"}>
          <IconDownload />下載 .srt
        </a>
        <label className={`ml-1 flex items-center gap-2 text-[13px] text-ink-soft ${m.has_timestamps ? "" : "opacity-50"}`}>
          <input type="checkbox" className="check" checked={time} disabled={!m.has_timestamps} onChange={(e) => setWithTime(e.target.checked)} />
          含時間戳記
        </label>
        <Slot name="result.transcript.toolbar" props={{ meeting: m }} />
        {copyMsg && <span className="text-[13px] text-ink-soft" role="status">{copyMsg}</span>}
      </div>

      {has ? (
        <ol className="-mx-3 space-y-0.5">
          {segs.map((s) => <Slot key={s.idx} name="result.transcript.row" props={{ meeting: m, segment: s }} />)}
        </ol>
      ) : (
        <p className="py-6 text-center text-ink-soft">{m.status === "failed" ? "沒有可顯示的逐字稿。" : "逐字稿還沒有內容。"}</p>
      )}
    </div>
  );
}
