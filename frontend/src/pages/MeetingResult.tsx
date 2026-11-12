import { useEffect, useState, type ReactNode } from "react";
import { useParams } from "react-router-dom";
import { ApiError, exportUrl, getHealth, getMeeting, retryMeeting, type Meeting, type Status } from "../api";
import ActionTable from "../components/ActionTable";
import ProgressBar from "../components/ProgressBar";
import { fmtTs } from "../format";

const POLL_MS = 2000;

const STATUS_LABEL: Record<Status, string> = {
  queued: "排隊中",
  transcribing: "轉寫中",
  summarizing: "摘要中",
  done: "完成",
  failed: "失敗",
};
const STATUS_STYLE: Record<Status, string> = {
  queued: "bg-slate-100 text-slate-700",
  transcribing: "bg-indigo-100 text-indigo-700",
  summarizing: "bg-indigo-100 text-indigo-700",
  done: "bg-green-100 text-green-700",
  failed: "bg-red-100 text-red-700",
};
const STAGE_LABEL = { transcribing: "轉寫", summarizing: "摘要" } as const;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border bg-white p-5">
      <h2 className="mb-3 text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export default function MeetingResult() {
  const { id = "" } = useParams();
  const [meeting, setMeeting] = useState<Meeting | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [sttReady, setSttReady] = useState(true);
  const [pollKey, setPollKey] = useState(0); // 重試後遞增，重新開始輪詢
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState<string | null>(null);

  // 每 2 秒輪詢，done 或 failed 時停止
  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const m = await getMeeting(id);
        if (cancelled) return;
        setMeeting(m);
        setNotFound(false);
        setLoadError(null);
        if (m.status === "queued") {
          getHealth().then((h) => !cancelled && setSttReady(h.stt_ready)).catch(() => {});
        }
        if (m.status === "done" || m.status === "failed") return;
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError && e.code === "NOT_FOUND") {
          setNotFound(true);
          return;
        }
        setLoadError(e instanceof Error ? e.message : "讀取失敗");
      }
      timer = window.setTimeout(tick, POLL_MS);
    };
    tick();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [id, pollKey]);

  const onRetry = async () => {
    setRetrying(true);
    setRetryError(null);
    try {
      await retryMeeting(id);
      setMeeting((m) => (m ? { ...m, status: "queued", error_message: null } : m));
      setPollKey((k) => k + 1);
    } catch (e) {
      setRetryError(e instanceof Error ? e.message : "重試失敗");
    } finally {
      setRetrying(false);
    }
  };

  if (notFound) {
    return (
      <div className="py-16 text-center">
        <p className="text-xl font-medium">找不到這場會議</p>
        <p className="mt-2 text-sm text-slate-500">網址可能有誤，或這場會議不存在。</p>
      </div>
    );
  }
  if (!meeting) {
    return <p className="py-16 text-center text-slate-500">{loadError ?? "載入中…"}</p>;
  }

  const m = meeting;
  const processing = m.status === "queued" || m.status === "transcribing" || m.status === "summarizing";

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">{m.title}</h1>
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLE[m.status]}`}>{STATUS_LABEL[m.status]}</span>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            日期：{m.meeting_date}　參與者：{m.participants.length ? m.participants.join("、") : "未填"}
          </p>
        </div>
        {m.status === "done" ? (
          <a href={exportUrl(m.id)} download className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">
            匯出 Markdown
          </a>
        ) : (
          <button type="button" disabled className="cursor-not-allowed rounded-md bg-slate-200 px-4 py-2 text-sm font-medium text-slate-400">
            匯出 Markdown
          </button>
        )}
      </header>

      {processing && (
        <div className="rounded-lg border bg-white p-5">
          <ProgressBar status={m.status} failedStage={m.failed_stage} />
          {m.status === "transcribing" && (
            <p className="mt-4 text-sm text-slate-600">轉寫可能需要數分鐘，請勿關閉服務。本頁會自動更新。</p>
          )}
          {m.status === "queued" && (
            <p className="mt-4 text-sm text-slate-600">
              {sttReady ? "排隊中，前面的會議轉寫完成後會輪到這場。" : "語音模型尚在下載或載入中（首次啟動需要數分鐘），完成後會自動開始轉寫。"}
            </p>
          )}
          {m.status === "summarizing" && <p className="mt-4 text-sm text-slate-600">逐字稿完成，正在產生摘要、待辦與決議…</p>}
          {loadError && <p className="mt-2 text-sm text-amber-600">連線不穩，重新嘗試中：{loadError}</p>}
        </div>
      )}

      {m.status === "failed" && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-5">
          <ProgressBar status={m.status} failedStage={m.failed_stage} />
          <p className="mt-4 font-medium text-red-700">
            處理失敗（失敗階段：{m.failed_stage ? STAGE_LABEL[m.failed_stage] : "未知"}）
          </p>
          <p className="mt-1 break-words text-sm text-red-700">{m.error_message}</p>
          {m.failed_stage === "summarizing" && <p className="mt-1 text-xs text-red-600">逐字稿已保留，重試只會重跑摘要。</p>}
          <button type="button" onClick={onRetry} disabled={retrying}
            className="mt-4 rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-60">
            {retrying ? "重試中…" : "重試"}
          </button>
          {retryError && <p className="mt-2 text-sm text-red-700">{retryError}</p>}
        </div>
      )}

      {m.status === "done" && (
        <>
          <Section title="摘要">
            {m.summary ? (
              <>
                <p className="leading-relaxed">{m.summary.overview}</p>
                <h3 className="mb-1 mt-4 font-medium">重點</h3>
                <ul className="list-disc space-y-1 pl-5">
                  {m.summary.key_points.map((p, i) => <li key={i}>{p}</li>)}
                </ul>
              </>
            ) : <p className="text-slate-500">未擷取到</p>}
          </Section>

          <Section title="待辦事項"><ActionTable items={m.action_items ?? []} /></Section>

          <Section title="決議事項">
            {m.decisions && m.decisions.length > 0 ? (
              <ul className="list-disc space-y-1 pl-5">
                {m.decisions.map((d, i) => (
                  <li key={i}>{d.content} <span className="font-mono text-xs text-slate-500">（{fmtTs(d.source_sec)}）</span></li>
                ))}
              </ul>
            ) : <p className="text-slate-500">未擷取到</p>}
          </Section>

          <Section title="逐字稿">
            {m.transcript && m.transcript.length > 0 ? (
              <ol className="space-y-1.5 text-sm">
                {m.transcript.map((s) => (
                  <li key={s.idx} className="flex gap-3">
                    <span className="shrink-0 font-mono text-slate-500">[{fmtTs(s.start_sec)}]</span>
                    <span>{s.text}</span>
                  </li>
                ))}
              </ol>
            ) : <p className="text-slate-500">未擷取到</p>}
          </Section>
        </>
      )}
    </div>
  );
}
