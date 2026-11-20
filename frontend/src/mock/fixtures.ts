/**
 * 共用的假資料（S0-B）：三種狀態的會議，形狀完全符合 K1、K6（給 Mock 層與測試共用）。
 * 內容為團隊自編，不是任何真實會議。模組要加欄位時，在自己的 mock.ts 裡擴充，不要改這裡。
 */
import type { Meeting, MeetingListItem } from "../api/types";

const base = {
  participants: ["小明", "小華"],
  error_message: null,
  failed_stage: null,
  input_type: "audio" as const,
  template: "general",
  is_demo: false,
  want_summary: true,
  keep_audio: true,
  audio_available: false,
  has_timestamps: true,
  created_at: "2026-11-20T08:00:00+00:00",
  updated_at: "2026-11-20T08:05:00+00:00",
};

const transcript = [
  { idx: 0, start_sec: 0, end_sec: 5, speaker: "小明", text: "今天確認期末專題的進度。" },
  { idx: 1, start_sec: 5, end_sec: 12, speaker: "小華", text: "前端畫面這週可以完成初版。" },
  { idx: 2, start_sec: 12, end_sec: 20, speaker: "小明", text: "測試資料我下週五前補齊。" },
  { idx: 3, start_sec: 20, end_sec: 26, speaker: "小華", text: "簡報就統一用學校的範本。" },
];

export const doneMeeting: Meeting = {
  ...base,
  id: "demo-done",
  title: "專題進度會議",
  meeting_date: "2026-11-20",
  duration_sec: 26,
  status: "done",
  transcript_complete: true,
  chunks_total: 1,
  chunks_done: 1,
  transcript,
  summary: {
    overview: "確認期末專題進度：前端本週出初版，測試資料下週五前補齊，簡報統一使用學校範本。",
    key_points: [
      { text: "前端畫面本週完成初版", source_idx: 1, source_sec: 5 },
      { text: "簡報統一使用學校範本", source_idx: null, source_sec: null },
    ],
  },
  action_items: [
    { id: 1, owner: "小明", task: "補齊測試資料", due: "下週五", is_done: false, source_idx: 2, source_sec: 12 },
    { id: 2, owner: "未指定", task: "確認部署方式", due: null, is_done: false, source_idx: null, source_sec: null },
  ],
  decisions: [{ id: 1, content: "簡報統一使用學校的範本", source_idx: 3, source_sec: 20 }],
};

export const transcribingMeeting: Meeting = {
  ...base,
  id: "demo-transcribing",
  title: "轉寫中的會議",
  meeting_date: "2026-11-19",
  duration_sec: 1800,
  status: "transcribing",
  transcript_complete: false,
  chunks_total: 3,
  chunks_done: 1,
  transcript: transcript.slice(0, 2),
  audio_available: true,
};

export const failedMeeting: Meeting = {
  ...base,
  id: "demo-failed",
  title: "摘要失敗的會議",
  meeting_date: "2026-11-18",
  duration_sec: 26,
  status: "failed",
  failed_stage: "summarizing",
  error_message: "Gemini 額度或速率已達上限（HTTP 429），請稍後再按重試，或確認方案額度",
  transcript_complete: true,
  chunks_total: 1,
  chunks_done: 1,
  transcript,
};

export const fixtureMeetings: Meeting[] = [doneMeeting, transcribingMeeting, failedMeeting];

/** 長會議（約 60 分鐘、1000 句），用來量測逐字稿分頁的渲染（S0B-005）。只放在 Mock 的列表裡。 */
export const longMeeting: Meeting = {
  ...doneMeeting,
  id: "demo-long",
  title: "長會議（1000 句，效能測試用）",
  meeting_date: "2026-11-17",
  duration_sec: 3600,
  transcript: Array.from({ length: 1000 }, (_, i) => ({
    idx: i, start_sec: i * 3.6, end_sec: i * 3.6 + 3.5, speaker: i % 2 ? "小華" : "小明",
    text: `第 ${i + 1} 句：這是用來測試長逐字稿顯示效能的自編內容。`,
  })),
};

export function toListItem(m: Meeting): MeetingListItem {
  const actions = m.action_items ?? [];
  return {
    id: m.id, title: m.title, meeting_date: m.meeting_date, participants: m.participants,
    duration_sec: m.duration_sec, status: m.status, failed_stage: m.failed_stage, input_type: m.input_type,
    transcript_complete: m.transcript_complete, is_demo: Boolean(m.is_demo), action_total: actions.length,
    action_done: actions.filter((a) => a.is_done).length, created_at: base.created_at,
  };
}
