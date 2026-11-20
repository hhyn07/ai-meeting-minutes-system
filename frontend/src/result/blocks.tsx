/**
 * 結果頁的基線區塊（v0.3 的畫面，S0-B PR 2 拆成獨立元件），由 result/baseline.ts 登記到槽位。
 * 每個元件都從 useResult() 取資料，並遵守 readOnly（K8）。
 */
import { useNavigate } from "react-router-dom";
import {
  deleteMeeting, exportUrl, retryMeeting, setActionDone, type Segment, type Stage, type TextItem,
} from "../api";
import ActionTable, { SourceButton } from "../components/ActionTable";
import ProgressBar from "../components/ProgressBar";
import { fmtTs, nearestIdx } from "../format";
import type { SourceRef } from "../api/types";
import { useResult, type ResultContextValue } from "./ResultContext";
import Section from "./Section";

const STAGE_LABEL: Record<Stage, string> = { transcribing: "轉寫", summarizing: "摘要" };

// ---------- result.summary.sections ----------

export function OverviewSection() {
  const { meeting: m } = useResult();
  return (
    <Section title="摘要">
      {m.summary ? <p className="leading-relaxed">{m.summary.overview}</p> : <p className="text-slate-500">未擷取到</p>}
    </Section>
  );
}

/** 重點（K6）：舊資料是字串、新資料是物件；有來源時顯示來源標籤（沒有來源不標「來源未確認」，§5.4 驗收 4）。 */
export function KeyPointsSection() {
  const { meeting: m, jumpTo } = useResult();
  const points = (m.summary?.key_points ?? []).map((p): TextItem =>
    typeof p === "string" ? { text: p, source_idx: null, source_sec: null } : p);
  return (
    <Section title="重點">
      {points.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5">
          {points.map((p, i) => (
            <li key={i}>
              {p.text}
              {p.source_idx !== null && <>　<SourceButton src={p} hasTimestamps={m.has_timestamps} onJump={jumpTo} /></>}
            </li>
          ))}
        </ul>
      ) : <p className="text-slate-500">未擷取到</p>}
    </Section>
  );
}

export function ActionsSection() {
  const { meeting: m, run, patchMeeting, jumpTo, readOnly } = useResult();
  const onToggle = (itemId: number, done: boolean) =>
    run(async () => {
      const updated = await setActionDone(m.id, itemId, done);
      patchMeeting((cur) => ({ ...cur, action_items: (cur.action_items ?? []).map((a) => (a.id === updated.id ? updated : a)) }));
    });
  return (
    <Section title="待辦事項">
      <ActionTable items={m.action_items ?? []} hasTimestamps={m.has_timestamps} readOnly={readOnly}
        onToggle={(item, done) => void onToggle(item.id, done)} onJump={jumpTo} />
    </Section>
  );
}

export function DecisionsSection() {
  const { meeting: m, jumpTo } = useResult();
  return (
    <Section title="決議事項">
      {m.decisions && m.decisions.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5">
          {m.decisions.map((d) => (
            <li key={d.id}>{d.content}　<SourceButton src={d} hasTimestamps={m.has_timestamps} onJump={jumpTo} /></li>
          ))}
        </ul>
      ) : <p className="text-slate-500">未擷取到</p>}
    </Section>
  );
}

// ---------- result.banner ----------

/** FAKE_LLM 開啟時固定提示（S0A-014、S0B-003）。 */
export function FakeLlmBanner() {
  const { health } = useResult();
  if (!health.fakeLlm) return null;
  return (
    <p className="rounded-md bg-sky-50 px-4 py-3 text-sm text-sky-900" role="note">
      開發模式（FAKE_LLM）：逐字稿與摘要是固定的範例內容，沒有呼叫 Gemini，也不是這場會議的真實結果。
    </p>
  );
}

/** 處理中與失敗時的進度框（含重試）。 */
export function StatusBanner() {
  const { meeting: m, busy, run, readOnly, health } = useResult();
  const failed = m.status === "failed";
  return (
    <div className={`rounded-lg border p-5 ${failed ? "border-red-200 bg-red-50" : "bg-white"}`}>
      <ProgressBar status={m.status} failedStage={m.failed_stage} inputType={m.input_type} wantSummary={m.want_summary}
        chunksDone={m.chunks_done} chunksTotal={m.chunks_total} />
      {m.status === "queued" && <p className="mt-4 text-sm text-slate-600">排隊中，前面的會議轉寫完成後會輪到這場。</p>}
      {m.status === "transcribing" && (
        <p className="mt-4 text-sm text-slate-600">
          正在用 Gemini 轉寫。每轉完一段就會出現在下方的逐字稿，不必等到全部完成；本頁會自動更新。
        </p>
      )}
      {m.status === "summarizing" && <p className="mt-4 text-sm text-slate-600">逐字稿已完成，可以先在下方閱讀、下載；正在產生摘要、待辦與決議…</p>}
      {failed && (
        <>
          <p className="mt-4 font-medium text-red-700">處理失敗（失敗階段：{m.failed_stage ? STAGE_LABEL[m.failed_stage] : "未知"}）</p>
          <p className="mt-1 break-words text-sm text-red-700">{m.error_message}</p>
          {m.transcript.length > 0 && (
            <p className="mt-1 text-xs text-red-600">
              {m.transcript_complete ? "逐字稿已保留，重試只會重跑摘要。" : "已完成的逐字稿已保留，重試會從中斷處接續轉寫。"}
            </p>
          )}
          {!health.llmConfigured && !health.fakeLlm && <p className="mt-1 text-xs text-red-600">伺服器尚未設定 GEMINI_API_KEY，請先設定並重新啟動服務。</p>}
          {!readOnly && (
            <button type="button" onClick={() => void run(() => retryMeeting(m.id), true)} disabled={busy}
              className="mt-4 rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-60">
              {busy ? "重試中…" : "重試"}
            </button>
          )}
        </>
      )}
    </div>
  );
}

// ---------- result.headerActions、result.exportMenu ----------

export function EditButton() {
  const { processing, editing, setEditing } = useResult();
  return (
    <button type="button" onClick={() => setEditing(!editing)} disabled={processing}
      title={processing ? "處理中無法修改" : ""}
      className="rounded-md border border-slate-300 px-3 py-2 text-sm hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40">編輯資料</button>
  );
}

export function DeleteButton() {
  const { meeting: m, processing, busy, run } = useResult();
  const navigate = useNavigate();
  const onDelete = () => {
    if (!window.confirm(`確定要刪除「${m.title}」嗎？逐字稿、摘要、待辦、決議與音檔都會一併刪除，無法復原。`)) return;
    void run(async () => {
      await deleteMeeting(m.id);
      navigate("/");
    });
  };
  return (
    <button type="button" onClick={onDelete} disabled={processing || busy}
      title={processing ? "處理中無法刪除" : ""}
      className="rounded-md border border-red-200 px-3 py-2 text-sm text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40">刪除會議</button>
  );
}

export function MarkdownExport() {
  const { meeting: m } = useResult();
  return m.status === "done" ? (
    <a href={exportUrl(m.id)} download className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">匯出 Markdown</a>
  ) : (
    <button type="button" disabled title="摘要完成後才能匯出（逐字稿可在「逐字稿」分頁下載）"
      className="cursor-not-allowed rounded-md bg-slate-200 px-4 py-2 text-sm font-medium text-slate-400">匯出 Markdown</button>
  );
}

// ---------- result.transcript.row ----------

export function TranscriptRow({ segment: s }: { segment: Segment }) {
  const { meeting: m, highlightIdx } = useResult();
  return (
    <li id={`seg-${s.idx}`} className={`flex gap-3 rounded px-2 py-1 ${highlightIdx === s.idx ? "bg-yellow-100" : ""}`}>
      <span className="w-14 shrink-0 font-mono text-slate-500">
        {m.has_timestamps ? `[${fmtTs(s.start_sec)}]` : `#${s.idx + 1}`}
      </span>
      <span>
        {s.speaker && <span className="mr-1 font-medium text-slate-700">{s.speaker}：</span>}
        {s.text}
      </span>
    </li>
  );
}

// ---------- result.jumpHandlers ----------

/** 基線：切到逐字稿分頁並標亮來源句（P0 舊資料沒有 source_idx 時，依時間找最接近的句子）。 */
export function jumpToTranscript(src: SourceRef, ctx: ResultContextValue) {
  const idx = src.source_idx ?? nearestIdx(ctx.meeting.transcript, src.source_sec ?? 0);
  ctx.setHighlightIdx(idx);
  ctx.setTab("transcript");
}
