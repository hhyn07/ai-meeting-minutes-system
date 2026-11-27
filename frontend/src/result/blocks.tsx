/**
 * 結果頁的基線區塊（v0.3 的畫面，S0-B PR 2 拆成獨立元件），由 result/baseline.ts 登記到槽位。
 * 每個元件都從 useResult() 取資料，並遵守 readOnly（K8）。
 */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  deleteMeeting, exportUrl, retryMeeting, setActionDone, type Segment, type Stage, type TextItem,
} from "../api";
import ActionTable, { SourceButton } from "../components/ActionTable";
import Banner from "../components/Banner";
import ConfirmDialog from "../components/ConfirmDialog";
import { IconDownload, IconPencil, IconTrash } from "../components/icons";
import ProgressBar from "../components/ProgressBar";
import { hasSpeakers, SegmentBody, segmentClass, timeCellClass } from "../components/SegmentLine";
import { fmtTs, nearestIdx } from "../format";
import type { SourceRef } from "../api/types";
import { useResult, type ResultContextValue } from "./ResultContext";
import Section from "./Section";

const STAGE_LABEL: Record<Stage, string> = { transcribing: "轉寫", summarizing: "摘要" };

/** 區塊沒有內容時的統一說法 */
const Empty = () => <p className="text-ink-soft">未擷取到</p>;

// ---------- result.summary.sections ----------

export function OverviewSection() {
  const { meeting: m } = useResult();
  return (
    <Section title="摘要">
      {m.summary ? <p className="max-w-[60rem] whitespace-pre-line text-base leading-8 text-ink">{m.summary.overview}</p> : <Empty />}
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
        <ul className="max-w-[60rem] space-y-2">
          {points.map((p, i) => (
            <li key={i} className="flex gap-3">
              <span aria-hidden="true" className="mt-[11px] h-1.5 w-1.5 shrink-0 rounded-full bg-steel-400" />
              <div className="min-w-0 text-base leading-7">
                {p.text}
                {p.source_idx !== null && <>{" "}<SourceButton src={p} hasTimestamps={m.has_timestamps} onJump={jumpTo} /></>}
              </div>
            </li>
          ))}
        </ul>
      ) : <Empty />}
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
  const items = m.action_items ?? [];
  return (
    <Section title="待辦事項" meta={items.length > 0 ? `已完成 ${items.filter((a) => a.is_done).length}/${items.length}` : undefined}>
      <ActionTable items={items} hasTimestamps={m.has_timestamps} readOnly={readOnly}
        onToggle={(item, done) => void onToggle(item.id, done)} onJump={jumpTo} />
    </Section>
  );
}

export function DecisionsSection() {
  const { meeting: m, jumpTo } = useResult();
  return (
    <Section title="決議事項">
      {m.decisions && m.decisions.length > 0 ? (
        <ul className="max-w-[60rem] space-y-2">
          {m.decisions.map((d) => (
            <li key={d.id} className="border-l-2 border-steel-300 pl-4 text-base leading-7">
              {d.content}{" "}<SourceButton src={d} hasTimestamps={m.has_timestamps} onJump={jumpTo} />
            </li>
          ))}
        </ul>
      ) : <Empty />}
    </Section>
  );
}

// ---------- result.banner ----------

/** FAKE_LLM 開啟時固定提示（S0A-014、S0B-003）。 */
export function FakeLlmBanner() {
  const { health } = useResult();
  if (!health.fakeLlm) return null;
  return (
    <Banner tone="info" role="note">
      開發模式（FAKE_LLM）：逐字稿與摘要是固定的範例內容，沒有呼叫 Gemini，也不是這場會議的真實結果。
    </Banner>
  );
}

/** 處理中與失敗時的進度框（含重試）。失敗訊息：先給白話說明與下一步，技術細節收在「查看詳細原因」。 */
export function StatusBanner() {
  const { meeting: m, busy, run, readOnly, health } = useResult();
  const failed = m.status === "failed";
  return (
    <div className="rounded-xl border border-line-strong bg-white px-4 py-4 sm:px-5">
      <ProgressBar status={m.status} failedStage={m.failed_stage} inputType={m.input_type} wantSummary={m.want_summary}
        chunksDone={m.chunks_done} chunksTotal={m.chunks_total} />
      {m.status === "queued" && <p className="mt-5 text-sm text-ink-soft">排隊中，前面的會議轉寫完成後會輪到這場。</p>}
      {m.status === "transcribing" && (
        <p className="mt-5 text-sm text-ink-soft">
          正在用 Gemini 轉寫。每轉完一段就會出現在下方的逐字稿，不必等到全部完成；本頁會自動更新。
        </p>
      )}
      {m.status === "summarizing" && <p className="mt-5 text-sm text-ink-soft">逐字稿已完成，可以先在下方閱讀、下載；正在產生摘要、待辦與決議…</p>}
      {failed && (
        <div className="mt-5 rounded-md border border-bad-border bg-bad-bg px-4 py-3.5 text-sm text-bad-text">
          <p className="font-semibold">處理失敗（失敗階段：{m.failed_stage ? STAGE_LABEL[m.failed_stage] : "未知"}）</p>
          <p className="mt-1">可能是服務暫時忙碌或額度用盡。請稍後按「重試」；若一再失敗，請確認伺服器的 Gemini 金鑰與額度。</p>
          {m.transcript.length > 0 && (
            <p className="mt-1">
              {m.transcript_complete ? "逐字稿已保留，重試只會重跑摘要。" : "已完成的逐字稿已保留，重試會從中斷處接續轉寫。"}
            </p>
          )}
          {!health.llmConfigured && !health.fakeLlm && <p className="mt-1">伺服器尚未設定 GEMINI_API_KEY，請先設定並重新啟動服務。</p>}
          {m.error_message && (
            <details className="mt-2 text-xs">
              <summary className="cursor-pointer select-none font-medium">查看詳細原因</summary>
              <p className="mt-1 break-words">{m.error_message}</p>
            </details>
          )}
          {!readOnly && (
            <button type="button" onClick={() => void run(() => retryMeeting(m.id), true)} disabled={busy} className="btn-primary mt-3.5">
              {busy ? "重試中…" : "重試"}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// ---------- result.headerActions、result.exportMenu ----------
// 層級：匯出 Markdown 是主要動作（實心）；編輯資料、重新產生為次要（外框）；刪除會議是低調的危險動作（無外框、紅字）。

export function EditButton() {
  const { processing, editing, setEditing } = useResult();
  return (
    <button type="button" onClick={() => setEditing(!editing)} disabled={processing}
      title={processing ? "處理中無法修改" : ""} className="btn-secondary"><IconPencil />編輯資料</button>
  );
}

export function DeleteButton() {
  const { meeting: m, processing, busy, run } = useResult();
  const navigate = useNavigate();
  const [confirm, setConfirm] = useState(false);
  const onDelete = () => {
    setConfirm(false);
    void run(async () => {
      await deleteMeeting(m.id);
      navigate("/");
    });
  };
  return (
    <>
      <button type="button" onClick={() => setConfirm(true)} disabled={processing || busy}
        title={processing ? "處理中無法刪除" : ""} className="btn-danger"><IconTrash />刪除會議</button>
      {confirm && (
        <ConfirmDialog tone="danger" title={`刪除「${m.title}」？`} confirmLabel="刪除會議"
          description="逐字稿、摘要、待辦、決議與音檔都會一併刪除，無法復原。" onConfirm={onDelete} onClose={() => setConfirm(false)} />
      )}
    </>
  );
}

export function MarkdownExport() {
  const { meeting: m } = useResult();
  return m.status === "done" ? (
    <a href={exportUrl(m.id)} download className="btn-primary"><IconDownload />匯出 Markdown</a>
  ) : (
    <button type="button" disabled title="摘要完成後才能匯出（逐字稿可在「逐字稿」分頁下載）" className="btn-secondary"><IconDownload />匯出 Markdown</button>
  );
}

// ---------- result.transcript.row ----------

export function TranscriptRow({ segment: s }: { segment: Segment }) {
  const { meeting: m, highlightIdx } = useResult();
  const withSpeakers = hasSpeakers(m.transcript);
  const state = highlightIdx === s.idx ? "highlight" : "idle";
  return (
    <li id={`seg-${s.idx}`} className={segmentClass(state, false, withSpeakers)}>
      <SegmentBody segment={s} withSpeakers={withSpeakers}
        time={<span className={timeCellClass}>{m.has_timestamps ? fmtTs(s.start_sec) : `#${s.idx + 1}`}</span>} />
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
