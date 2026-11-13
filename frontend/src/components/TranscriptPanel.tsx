import { useState } from "react";
import { transcriptUrl, type Meeting } from "../api";
import { fmtTs, transcriptText } from "../format";

interface Props {
  meeting: Meeting;
  highlightIdx: number | null;
}

/** 逐字稿：一產生就顯示並可下載，不等摘要。轉寫進行中會隨每一段完成而增加。 */
export default function TranscriptPanel({ meeting: m, highlightIdx }: Props) {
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

  const btn = "rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50";
  const off = "pointer-events-none opacity-40";

  return (
    <div className="space-y-4">
      {note && <p className="text-sm text-slate-600" aria-live="polite">{note}</p>}

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={`${btn} ${has ? "" : off}`} disabled={!has} onClick={onCopy}>複製全文</button>
        <a className={`${btn} ${has ? "" : off}`} href={has ? transcriptUrl(m.id, "txt", time) : undefined} download>下載 .txt</a>
        <a className={`${btn} ${has && m.has_timestamps ? "" : off}`} href={has && m.has_timestamps ? transcriptUrl(m.id, "srt") : undefined}
          download title={m.has_timestamps ? "" : "這份逐字稿沒有時間戳記"}>下載 .srt</a>
        <label className={`flex items-center gap-1.5 text-sm text-slate-600 ${m.has_timestamps ? "" : "opacity-50"}`}>
          <input type="checkbox" checked={time} disabled={!m.has_timestamps} onChange={(e) => setWithTime(e.target.checked)} />
          含時間戳記
        </label>
        {copyMsg && <span className="text-sm text-slate-600" role="status">{copyMsg}</span>}
      </div>

      {has ? (
        <ol className="space-y-1.5 text-sm">
          {segs.map((s) => (
            <li key={s.idx} id={`seg-${s.idx}`}
              className={`flex gap-3 rounded px-2 py-1 ${highlightIdx === s.idx ? "bg-yellow-100" : ""}`}>
              <span className="w-14 shrink-0 font-mono text-slate-500">
                {m.has_timestamps ? `[${fmtTs(s.start_sec)}]` : `#${s.idx + 1}`}
              </span>
              <span>
                {s.speaker && <span className="mr-1 font-medium text-slate-700">{s.speaker}：</span>}
                {s.text}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-slate-500">{m.status === "failed" ? "沒有可顯示的逐字稿。" : "逐字稿還沒有內容。"}</p>
      )}
    </div>
  );
}
