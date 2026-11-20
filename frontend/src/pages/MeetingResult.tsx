import { FormEvent, useEffect, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ApiError, deleteAudio, deleteMeeting, exportUrl, getHealth, getMeeting, retryMeeting, setActionDone,
  summarizeMeeting, updateMeeting, type ActionItem, type Meeting, type Stage,
} from "../api";
import ActionTable, { SourceButton } from "../components/ActionTable";
import ProgressBar from "../components/ProgressBar";
import StatusBadge, { isProcessing } from "../components/StatusBadge";
import TranscriptPanel from "../components/TranscriptPanel";
import { nearestIdx } from "../format";

const POLL_MS = 2000;
const STAGE_LABEL: Record<Stage, string> = { transcribing: "轉寫", summarizing: "摘要" };

type Tab = "summary" | "transcript";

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
  const navigate = useNavigate();
  const [meeting, setMeeting] = useState<Meeting | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [llmConfigured, setLlmConfigured] = useState(true);
  const [pollKey, setPollKey] = useState(0); // 重試或要求摘要後遞增，重新開始輪詢
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab | null>(null);
  const [highlight, setHighlight] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);

  // 每 2 秒輪詢；done、failed、transcribed 時停止。轉寫進行中，回應已含目前完成的逐字稿。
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
        if (m.status === "done" || m.status === "failed" || m.status === "transcribed") return;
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
    void tick();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [id, pollKey]);

  useEffect(() => {
    getHealth().then((h) => setLlmConfigured(h.llm_configured)).catch(() => {});
  }, []);

  // 第一次載入時決定預設分頁：已完成看摘要，處理中先看逐字稿（之後不再自動切換，避免打斷閱讀）
  useEffect(() => {
    if (meeting && tab === null) setTab(meeting.status === "done" ? "summary" : "transcript");
  }, [meeting, tab]);

  useEffect(() => {
    if (tab === "transcript" && highlight !== null) {
      window.setTimeout(() => document.getElementById(`seg-${highlight}`)?.scrollIntoView({ block: "center", behavior: "smooth" }), 0);
    }
  }, [tab, highlight]);

  const run = async (fn: () => Promise<unknown>, restartPolling = false) => {
    setBusy(true);
    setActionError(null);
    try {
      await fn();
      if (restartPolling) setPollKey((k) => k + 1);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "操作失敗");
    } finally {
      setBusy(false);
    }
  };

  const onRetry = () => run(() => retryMeeting(id), true);
  const onSummarize = () => run(() => summarizeMeeting(id), true);
  const onDelete = () => {
    if (!meeting || !window.confirm(`確定要刪除「${meeting.title}」嗎？逐字稿、摘要、待辦、決議與音檔都會一併刪除，無法復原。`)) return;
    void run(async () => {
      await deleteMeeting(id);
      navigate("/");
    });
  };
  const onDeleteAudio = () => {
    if (!window.confirm("確定要刪除音檔嗎？逐字稿與摘要不受影響，但之後無法重新轉寫。")) return;
    void run(async () => {
      await deleteAudio(id);
      setMeeting((m) => (m ? { ...m, audio_available: false } : m));
    });
  };
  const onToggle = (item: ActionItem, done: boolean) =>
    run(async () => {
      const updated = await setActionDone(id, item.id, done);
      setMeeting((m) => (m ? { ...m, action_items: (m.action_items ?? []).map((a) => (a.id === updated.id ? updated : a)) } : m));
    });
  const onJump = (src: { source_idx: number | null; source_sec: number | null }) => {
    if (!meeting) return;
    const idx = src.source_idx ?? nearestIdx(meeting.transcript, src.source_sec ?? 0);
    setHighlight(idx);
    setTab("transcript");
  };

  if (notFound) {
    return (
      <div className="py-16 text-center">
        <p className="text-xl font-medium">找不到這場會議</p>
        <p className="mt-2 text-sm text-slate-500">網址可能有誤，或這場會議已被刪除。</p>
      </div>
    );
  }
  if (!meeting) return <p className="py-16 text-center text-slate-500">{loadError ?? "載入中…"}</p>;

  const m = meeting;
  const processing = isProcessing(m.status);
  const currentTab: Tab = tab ?? "transcript";
  const showBar = processing || m.status === "failed";

  const tabBtn = (k: Tab, label: string, badge?: string) => (
    <button type="button" role="tab" aria-selected={currentTab === k} onClick={() => setTab(k)}
      className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${currentTab === k ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
      {label}{badge && <span className="ml-1.5 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{badge}</span>}
    </button>
  );

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold">{m.title}</h1>
            <StatusBadge status={m.status} />
          </div>
          <p className="mt-1 text-sm text-slate-500">
            日期：{m.meeting_date}　參與者：{m.participants.length ? m.participants.join("、") : "未填"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => setEditing((v) => !v)} disabled={processing}
            title={processing ? "處理中無法修改" : ""}
            className="rounded-md border border-slate-300 px-3 py-2 text-sm hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40">編輯資料</button>
          <button type="button" onClick={onDelete} disabled={processing || busy}
            title={processing ? "處理中無法刪除" : ""}
            className="rounded-md border border-red-200 px-3 py-2 text-sm text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40">刪除會議</button>
          {m.status === "done" ? (
            <a href={exportUrl(m.id)} download className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">匯出 Markdown</a>
          ) : (
            <button type="button" disabled title="摘要完成後才能匯出（逐字稿可在「逐字稿」分頁下載）"
              className="cursor-not-allowed rounded-md bg-slate-200 px-4 py-2 text-sm font-medium text-slate-400">匯出 Markdown</button>
          )}
        </div>
      </header>

      {editing && (
        <EditForm meeting={m} onCancel={() => setEditing(false)} onSaved={(patch) => {
          setMeeting((cur) => (cur ? { ...cur, ...patch } : cur));
          setEditing(false);
        }} />
      )}

      {actionError && <p className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{actionError}</p>}

      {showBar && (
        <div className={`rounded-lg border p-5 ${m.status === "failed" ? "border-red-200 bg-red-50" : "bg-white"}`}>
          <ProgressBar status={m.status} failedStage={m.failed_stage} inputType={m.input_type} wantSummary={m.want_summary}
            chunksDone={m.chunks_done} chunksTotal={m.chunks_total} />
          {m.status === "queued" && <p className="mt-4 text-sm text-slate-600">排隊中，前面的會議轉寫完成後會輪到這場。</p>}
          {m.status === "transcribing" && (
            <p className="mt-4 text-sm text-slate-600">
              正在用 Gemini 轉寫。每轉完一段就會出現在下方的逐字稿，不必等到全部完成；本頁會自動更新。
            </p>
          )}
          {m.status === "summarizing" && <p className="mt-4 text-sm text-slate-600">逐字稿已完成，可以先在下方閱讀、下載；正在產生摘要、待辦與決議…</p>}
          {loadError && <p className="mt-2 text-sm text-amber-600">連線不穩，重新嘗試中：{loadError}</p>}
          {m.status === "failed" && (
            <>
              <p className="mt-4 font-medium text-red-700">處理失敗（失敗階段：{m.failed_stage ? STAGE_LABEL[m.failed_stage] : "未知"}）</p>
              <p className="mt-1 break-words text-sm text-red-700">{m.error_message}</p>
              {m.transcript.length > 0 && (
                <p className="mt-1 text-xs text-red-600">
                  {m.transcript_complete ? "逐字稿已保留，重試只會重跑摘要。" : "已完成的逐字稿已保留，重試會從中斷處接續轉寫。"}
                </p>
              )}
              {!llmConfigured && <p className="mt-1 text-xs text-red-600">伺服器尚未設定 GEMINI_API_KEY，請先設定並重新啟動服務。</p>}
              <button type="button" onClick={onRetry} disabled={busy}
                className="mt-4 rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-60">
                {busy ? "重試中…" : "重試"}
              </button>
            </>
          )}
        </div>
      )}

      <div role="tablist" className="flex gap-1 border-b">
        {tabBtn("transcript", "逐字稿", m.transcript.length > 0 ? `${m.transcript.length} 句` : undefined)}
        {tabBtn("summary", "摘要與待辦", m.status === "done" ? undefined : m.status === "transcribed" ? "未產生" : "尚未完成")}
      </div>

      {currentTab === "transcript" && (
        <Section title="逐字稿">
          <TranscriptPanel meeting={m} highlightIdx={highlight} />
          {m.audio_available && (m.transcript_complete || m.input_type === "transcript") && !processing && (
            <p className="mt-4 border-t pt-3 text-xs text-slate-500">
              本機仍保留音檔。<button type="button" onClick={onDeleteAudio} disabled={busy} className="text-red-700 underline disabled:opacity-50">刪除音檔</button>
              （逐字稿與摘要不受影響）
            </p>
          )}
        </Section>
      )}

      {currentTab === "summary" && (
        <SummaryTab m={m} busy={busy} llmConfigured={llmConfigured} onSummarize={onSummarize} onToggle={onToggle} onJump={onJump} />
      )}
    </div>
  );
}

function SummaryTab({ m, busy, llmConfigured, onSummarize, onToggle, onJump }: {
  m: Meeting; busy: boolean; llmConfigured: boolean;
  onSummarize: () => void;
  onToggle: (item: ActionItem, done: boolean) => void;
  onJump: (src: { source_idx: number | null; source_sec: number | null }) => void;
}) {
  if (m.status === "transcribed") {
    return (
      <Section title="摘要與待辦">
        <p className="text-sm text-slate-600">這場會議只產生了逐字稿。需要的話，可以現在用逐字稿產生摘要、待辦與決議。</p>
        {!llmConfigured && <p className="mt-2 text-sm text-red-700">伺服器尚未設定 GEMINI_API_KEY，無法產生摘要。</p>}
        <button type="button" onClick={onSummarize} disabled={busy}
          className="mt-3 rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-60">產生摘要</button>
      </Section>
    );
  }
  if (m.status !== "done") {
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
      <Section title="摘要">
        {m.summary ? (
          <>
            <p className="leading-relaxed">{m.summary.overview}</p>
            <h3 className="mb-1 mt-4 font-medium">重點</h3>
            <ul className="list-disc space-y-1 pl-5">{m.summary.key_points.map((p, i) => <li key={i}>{typeof p === "string" ? p : p.text}</li>)}</ul>
          </>
        ) : <p className="text-slate-500">未擷取到</p>}
      </Section>
      <Section title="待辦事項">
        <ActionTable items={m.action_items ?? []} hasTimestamps={m.has_timestamps} onToggle={onToggle} onJump={onJump} />
      </Section>
      <Section title="決議事項">
        {m.decisions && m.decisions.length > 0 ? (
          <ul className="list-disc space-y-1 pl-5">
            {m.decisions.map((d) => (
              <li key={d.id}>{d.content}　<SourceButton src={d} hasTimestamps={m.has_timestamps} onJump={onJump} /></li>
            ))}
          </ul>
        ) : <p className="text-slate-500">未擷取到</p>}
      </Section>
    </div>
  );
}

function EditForm({ meeting, onCancel, onSaved }: {
  meeting: Meeting; onCancel: () => void;
  onSaved: (patch: Pick<Meeting, "title" | "meeting_date" | "participants">) => void;
}) {
  const [title, setTitle] = useState(meeting.title);
  const [date, setDate] = useState(meeting.meeting_date);
  const [participants, setParticipants] = useState(meeting.participants.join(", "));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await updateMeeting(meeting.id, { title, meeting_date: date, participants });
      onSaved({
        title: title.trim(), meeting_date: date,
        participants: participants.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "儲存失敗");
      setSaving(false);
    }
  };
  const input = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm";
  return (
    <form onSubmit={submit} className="grid gap-3 rounded-lg border bg-white p-5 sm:grid-cols-2">
      <label className="sm:col-span-2"><span className="mb-1 block text-sm font-medium">標題</span>
        <input className={input} value={title} maxLength={100} onChange={(e) => setTitle(e.target.value)} /></label>
      <label><span className="mb-1 block text-sm font-medium">日期</span>
        <input type="date" className={input} value={date} onChange={(e) => setDate(e.target.value)} required /></label>
      <label><span className="mb-1 block text-sm font-medium">參與者（逗號分隔）</span>
        <input className={input} value={participants} onChange={(e) => setParticipants(e.target.value)} /></label>
      {error && <p className="text-sm text-red-700 sm:col-span-2" role="alert">{error}</p>}
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={saving} className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60">儲存</button>
        <button type="button" onClick={onCancel} className="rounded-md border px-4 py-2 text-sm">取消</button>
      </div>
    </form>
  );
}
