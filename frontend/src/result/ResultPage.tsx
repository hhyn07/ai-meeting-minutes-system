/**
 * 會議結果頁（S0-B PR 2：由 v0.3 的 pages/MeetingResult.tsx 拆出）。
 *
 * 本檔只負責：讀取與輪詢、頁面骨架、ResultContext、深層連結（?seg=、?tab=）。
 * 畫面上的區塊都經由槽位登記（基線在 result/baseline.tsx），模組可以新增或覆蓋：
 *
 *   result.topbar → 標題列（result.headerActions、result.exportMenu）→ 編輯表單 → 錯誤訊息 →
 *   result.banner → 分頁 → 摘要分頁（result.summary.sections）／逐字稿分頁（result.transcript.*）
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useParams, useSearchParams } from "react-router-dom";
import { ApiError, getHealth, getMeeting, type Meeting, type SourceRef } from "../api";
import Slot from "../components/Slot";
import StatusBadge, { isProcessing } from "../components/StatusBadge";
import { getSlotItems } from "../slots";
import EditForm from "./EditForm";
import { ResultContext, type ResultContextValue, type ResultTab } from "./ResultContext";
import SummaryTab from "./SummaryTab";
import TranscriptTab from "./TranscriptTab";

export const POLL_MS = 2000;

/**
 * 路由用的結果頁：網址的會議 id 或查詢參數（?seg=、?tab=）改變時重新掛載，
 * 避免沿用上一場會議的標亮、分頁、編輯表單（例：從 M10 看板連續點兩個不同的來源句）。
 */
export function ResultRoute() {
  const { id = "" } = useParams();
  const { search } = useLocation();
  return <ResultPage key={`${id}${search}`} />;
}

interface Props {
  /** 唯讀模式（M18 分享頁）：不顯示任何修改操作 */
  readOnly?: boolean;
  /** 讀取會議的方式（M18 分享頁改用 token 讀取）；預設 GET /api/meetings/{id} */
  load?: (id: string) => Promise<Meeting>;
}

function parseSeg(v: string | null): number | null {
  if (v === null || !/^\d+$/.test(v)) return null;
  return Number(v);
}

export default function ResultPage({ readOnly = false, load = getMeeting }: Props) {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const [meeting, setMeeting] = useState<Meeting | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [health, setHealth] = useState({ llmConfigured: true, fakeLlm: false });
  const [pollKey, setPollKey] = useState(0); // 遞增＝立刻重讀並重新開始輪詢
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  // 深層連結：?tab=summary|transcript、?seg=<句編號>（M09、M10 跳回來源句用）
  const linkSeg = parseSeg(params.get("seg"));
  const linkTab = params.get("tab");
  const [tab, setTab] = useState<ResultTab | null>(
    linkTab === "summary" || linkTab === "transcript" ? linkTab : linkSeg !== null ? "transcript" : null);
  const [highlightIdx, setHighlightIdx] = useState<number | null>(linkSeg);
  const [editing, setEditing] = useState(false);
  const [currentSec, setCurrentSec] = useState(0);
  const seeker = useRef<((sec: number) => void) | null>(null);

  // 每 2 秒輪詢；done、failed、transcribed 時停止。轉寫進行中，回應已含目前完成的逐字稿。
  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    const tick = async () => {
      try {
        const m = await load(id);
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
  }, [id, pollKey, load]);

  useEffect(() => {
    getHealth().then((h) => setHealth({ llmConfigured: h.llm_configured, fakeLlm: Boolean(h.fake_llm) })).catch(() => {});
  }, []);

  // 第一次載入時決定預設分頁：已完成看摘要，處理中先看逐字稿（之後不再自動切換，避免打斷閱讀）
  useEffect(() => {
    if (meeting && tab === null) setTab(meeting.status === "done" || (meeting.status === "summarizing" && meeting.summary) ? "summary" : "transcript");
  }, [meeting, tab]);

  // 標亮的句子捲到畫面中央（點來源、深層連結 ?seg=）；逐字稿第一次出現時也要捲
  const hasTranscript = Boolean(meeting && meeting.transcript.length > 0);
  useEffect(() => {
    if (tab === "transcript" && highlightIdx !== null && hasTranscript) {
      window.setTimeout(() => document.getElementById(`seg-${highlightIdx}`)?.scrollIntoView?.({ block: "center", behavior: "smooth" }), 0);
    }
  }, [tab, highlightIdx, hasTranscript]);

  const reload = useCallback(() => setPollKey((k) => k + 1), []);

  const run = useCallback(async (fn: () => Promise<unknown>, restartPolling = false) => {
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
  }, []);

  const ctx = useMemo<ResultContextValue | null>(() => {
    if (!meeting) return null;
    const value: ResultContextValue = {
      meeting,
      reload,
      readOnly,
      processing: isProcessing(meeting.status),
      currentSec,
      setCurrentSec,
      seek: (sec) => seeker.current?.(sec),
      setSeeker: (fn) => { seeker.current = fn; },
      jumpTo: (src: SourceRef) => {
        for (const h of getSlotItems("result.jumpHandlers", value)) {
          try {
            h.handle(src, value);
          } catch (e) {
            console.error(`來源跳轉處理器 "${h.id}" 發生錯誤，已略過`, e);
          }
        }
      },
      highlightIdx,
      setHighlightIdx,
      tab: tab ?? "transcript",
      setTab,
      busy,
      run,
      patchMeeting: (fn) => setMeeting((m) => (m ? fn(m) : m)),
      health,
      editing,
      setEditing,
    };
    return value;
  }, [meeting, reload, readOnly, currentSec, highlightIdx, tab, busy, run, health, editing]);

  if (notFound) {
    return (
      <div className="py-16 text-center">
        <p className="text-xl font-medium">找不到這場會議</p>
        <p className="mt-2 text-sm text-slate-500">網址可能有誤，或這場會議已被刪除。</p>
      </div>
    );
  }
  if (!meeting || !ctx) return <p className="py-16 text-center text-slate-500">{loadError ?? "載入中…"}</p>;

  const m = meeting;
  const slotProps = { meeting: m };
  const tabBtn = (k: ResultTab, label: string, badge?: string) => (
    <button type="button" role="tab" aria-selected={ctx.tab === k} onClick={() => setTab(k)}
      className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${ctx.tab === k ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
      {label}{badge && <span className="ml-1.5 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{badge}</span>}
    </button>
  );

  return (
    <ResultContext.Provider value={ctx}>
      <div className="space-y-5">
        <Slot name="result.topbar" props={slotProps} />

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
            {!readOnly && <Slot name="result.headerActions" props={slotProps} />}
            <Slot name="result.exportMenu" props={slotProps} />
          </div>
        </header>

        {editing && !readOnly && (
          <EditForm meeting={m} onCancel={() => setEditing(false)} onSaved={(patch) => {
            setMeeting((cur) => (cur ? { ...cur, ...patch } : cur));
            setEditing(false);
          }} />
        )}

        {actionError && <p className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{actionError}</p>}
        {loadError && <p className="rounded-md bg-amber-50 px-4 py-2 text-sm text-amber-700" role="status">連線不穩，重新嘗試中：{loadError}</p>}

        <Slot name="result.banner" props={slotProps} />

        <div role="tablist" className="flex gap-1 border-b">
          {tabBtn("transcript", "逐字稿", m.transcript.length > 0 ? `${m.transcript.length} 句` : undefined)}
          {tabBtn("summary", "摘要與待辦", m.status === "done" || (m.status === "summarizing" && m.summary) ? undefined : m.status === "transcribed" ? "未產生" : "尚未完成")}
        </div>

        {ctx.tab === "transcript" ? <TranscriptTab /> : <SummaryTab />}
      </div>
    </ResultContext.Provider>
  );
}
