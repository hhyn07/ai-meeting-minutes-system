/**
 * 把 DEMO_RAW 組成一場 Meeting（Mock 模式用；行為比照後端 services/demo.py 的 load_demo）：
 * - 標題加「（示範）」；會議日期是今天；待辦的 due_in_days 換算成 due_date
 * - source_sec 一律由來源句的 start 回填（K5）；來源句不存在或為 null＝來源未確認（兩者皆 null）
 * - 狀態 done、is_demo 為 true、有音檔
 */
import type { ActionItem, Decision, Meeting, TextItem } from "../../api/types";
import type { DemoRaw } from "./demoData";

export const TITLE_SUFFIX = "（示範）";

const pad = (n: number) => String(n).padStart(2, "0");

/** YYYY-MM-DD（本地日期）；days 天後以 UTC 日曆計算，避開夏令時間造成的差一天。 */
export function isoDate(base: Date, days = 0): string {
  const d = new Date(Date.UTC(base.getFullYear(), base.getMonth(), base.getDate() + days));
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

export function demoTitle(base: string): string {
  const t = base.endsWith(TITLE_SUFFIX) ? base.slice(0, -TITLE_SUFFIX.length).trim() : base.trim();
  return `${t || "示範會議"}${TITLE_SUFFIX}`;
}

export function buildDemoMeeting(raw: DemoRaw, id: string, today: Date = new Date()): Meeting {
  const starts = new Map(raw.transcript.map((s, i) => [i, s.start]));
  const src = (idx: number | null | undefined) =>
    typeof idx === "number" && starts.has(idx) ? { source_idx: idx, source_sec: starts.get(idx)! } : { source_idx: null, source_sec: null };
  const text = (it: { text: string; source_idx: number | null }): TextItem => ({ text: it.text, ...src(it.source_idx) });
  const s = raw.summary;
  const actions: ActionItem[] = s.action_items.map((a, i) => ({
    id: i + 1, owner: a.owner, task: a.task, due: a.due, is_done: a.is_done === true, ...src(a.source_idx),
    due_date: a.due_in_days === undefined ? null : isoDate(today, a.due_in_days),
    edited_by_user: false, is_new: false, origin: "ai",
  }));
  const decisions: Decision[] = s.decisions.map((d, i) => ({
    id: i + 1, content: d.content, ...src(d.source_idx), edited_by_user: false, is_new: false, origin: "ai",
  }));
  return {
    id, title: demoTitle(raw.title), meeting_date: isoDate(today), participants: [...raw.participants],
    duration_sec: raw.duration_sec, status: "done", failed_stage: null, error_message: null,
    input_type: "audio", template: raw.template, is_demo: true, want_summary: true, keep_audio: true,
    audio_available: true, has_timestamps: true, transcript_complete: true, chunks_total: 1, chunks_done: 1,
    transcript: raw.transcript.map((t, idx) => ({ idx, start_sec: t.start, end_sec: t.end, speaker: t.speaker, text: t.text })),
    summary: { overview: s.overview, key_points: s.key_points.map(text), open_questions: s.open_questions.map(text), edited_by_user: false },
    action_items: actions, decisions, summary_stale: false, generated_at: new Date().toISOString(),
  };
}
