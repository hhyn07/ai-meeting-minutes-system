/**
 * 會議結果頁（S0-B PR 2：由 v0.3 的 pages/MeetingResult.tsx 拆出）。
 *
 * 本檔只負責：讀取與輪詢、頁面骨架、ResultContext、深層連結（?seg=、?tab=）。
 * 畫面上的區塊都經由槽位登記（基線在 result/baseline.tsx），模組可以新增或覆蓋：
 *
 *   標題列（result.headerActions、result.exportMenu）→ result.topbar（UI 重構起位於標題列下方，
 *   音檔播放器在這裡，捲動時黏在畫面頂端）→ 編輯表單 → 錯誤訊息 → result.banner → 分頁 →
 *   摘要分頁（result.summary.sections）／逐字稿分頁（result.transcript.*）
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import { ApiError, getHealth, getMeeting, type Meeting, type SourceRef } from "../api";
import Banner from "../components/Banner";
import { IconChevronLeft } from "../components/icons";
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
      <div className="py-20 text-center">
        <p className="text-xl font-semibold">找不到這場會議</p>
        <p className="mt-2 text-sm text-ink-soft">網址可能有誤，或這場會議已被刪除。</p>
        {!readOnly && <Link to="/" className="btn-secondary mt-6">回到會議列表</Link>}
      </div>
    );
  }
  if (!meeting || !ctx) {
    if (loadError) return <p className="py-20 text-center text-ink-soft">{loadError}</p>;
    return (
      <div className="space-y-4 py-2" aria-busy="true">
        <span className="sr-only">載入中…</span>
        <div className="h-7 w-1/3 animate-softpulse rounded bg-steel-100" />
        <div className="h-4 w-1/2 animate-softpulse rounded bg-steel-50" />
        <div className="h-64 animate-softpulse rounded-2xl bg-white" />
      </div>
    );
  }

  const m = meeting;
  const slotProps = { meeting: m };
  const tabBtn = (k: ResultTab, label: string, badge?: string) => (
    <button type="button" role="tab" aria-selected={ctx.tab === k} onClick={() => setTab(k)} className="seg-item">
      {label}{badge && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${ctx.tab === k ? "bg-white/20 text-white" : "bg-steel-100 text-ink-soft"}`}>{badge}</span>}
    </button>
  );

  return (
    <ResultContext.Provider value={ctx}>
      {/* 桌面：左欄釘住（標題、資訊、操作、分頁），右欄是播放器與內容；手機：由上而下 */}
      <div className="lg:grid lg:grid-cols-[17rem_minmax(0,1fr)] lg:gap-x-14 xl:grid-cols-[19rem_minmax(0,1fr)]">
        <aside className="space-y-7 lg:sticky lg:top-14 lg:self-start">
          <header className="space-y-6">
            {!readOnly && (
              <Link to="/" className="inline-flex items-center gap-0.5 text-[13px] font-bold text-ink-soft hover:text-primary">
                <IconChevronLeft />返回列表
              </Link>
            )}
            <div className="min-w-0">
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <StatusBadge status={m.status} />
                {m.is_demo && <span className="badge-neutral">示範會議</span>}
              </div>
              <h1 className="page-title break-words !text-[clamp(2rem,4.4vw,2.6rem)] lg:!text-[2.15rem] xl:!text-[2.4rem]">{m.title}</h1>
              <p className="mt-5 space-y-1.5 border-t-[3px] border-ink pt-4 text-sm text-ink-soft [&>span]:block">
                <span>日期　<span className="font-semibold text-ink">{m.meeting_date}</span></span>
                <span>參與者　<span className="font-semibold text-ink">{m.participants.length ? m.participants.join("、") : "未填"}</span></span>
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {!readOnly && <Slot name="result.headerActions" props={slotProps} />}
              <Slot name="result.exportMenu" props={slotProps} />
            </div>
          </header>

          <div role="tablist" className="seg lg:flex lg:w-full lg:flex-col lg:[&>button]:justify-between lg:[&>button]:py-3">
            {tabBtn("transcript", "逐字稿", m.transcript.length > 0 ? `${m.transcript.length} 句` : undefined)}
            {tabBtn("summary", "摘要與待辦", m.status === "done" || (m.status === "summarizing" && m.summary) ? undefined : m.status === "transcribed" ? "未產生" : "尚未完成")}
          </div>
        </aside>

        <div className="mt-8 min-w-0 space-y-6 lg:mt-0">
          <Slot name="result.topbar" props={slotProps} />

          {editing && !readOnly && (
            <EditForm meeting={m} onCancel={() => setEditing(false)} onSaved={(patch) => {
              setMeeting((cur) => (cur ? { ...cur, ...patch } : cur));
              setEditing(false);
            }} />
          )}

          {/* 提示區：沒有內容時整塊隱藏（empty:hidden），不留空白間距 */}
          <div className="space-y-3 empty:hidden">
            {actionError && <Banner tone="danger" role="alert">{actionError}</Banner>}
            {loadError && <Banner tone="warn" role="status">連線不穩，重新嘗試中：{loadError}</Banner>}
            <Slot name="result.banner" props={slotProps} />
          </div>

          <div role="tabpanel">{ctx.tab === "transcript" ? <TranscriptTab /> : <SummaryTab />}</div>
        </div>
      </div>
    </ResultContext.Provider>
  );
}
