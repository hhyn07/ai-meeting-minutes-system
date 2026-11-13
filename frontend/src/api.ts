export type Status = "queued" | "transcribing" | "summarizing" | "transcribed" | "done" | "failed";
export type Stage = "transcribing" | "summarizing";

export interface Segment { idx: number; start_sec: number; end_sec: number; speaker: string | null; text: string }
/** source_sec 為 null＝來源未確認；source_idx 為 null 但有 source_sec＝P0 舊資料，只顯示時間 */
export interface ActionItem {
  id: number; owner: string; task: string; due: string | null; is_done: boolean;
  source_idx: number | null; source_sec: number | null;
}
export interface Decision { id: number; content: string; source_idx: number | null; source_sec: number | null }
export interface Summary { overview: string; key_points: string[] }

export interface Meeting {
  id: string;
  title: string;
  meeting_date: string;
  participants: string[];
  duration_sec: number | null;
  status: Status;
  failed_stage: Stage | null;
  error_message: string | null;
  input_type: "audio" | "transcript";
  want_summary: boolean;
  keep_audio: boolean;
  audio_available: boolean;
  has_timestamps: boolean;
  /** 逐字稿已完整（可下載完整版）。轉寫進行中 transcript 會逐段增加，此值為 false */
  transcript_complete: boolean;
  chunks_total: number;
  chunks_done: number;
  transcript: Segment[];
  summary?: Summary | null;
  action_items?: ActionItem[] | null;
  decisions?: Decision[] | null;
}

export interface MeetingListItem {
  id: string; title: string; meeting_date: string; participants: string[];
  duration_sec: number | null; status: Status; failed_stage: Stage | null;
  input_type: "audio" | "transcript"; transcript_complete: boolean;
  action_total: number; action_done: number; created_at: string;
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request<T>(input: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(input, init);
  } catch {
    throw new ApiError("NETWORK", "無法連線到伺服器，請確認服務是否已啟動", 0);
  }
  if (!res.ok) {
    let code = "UNKNOWN";
    let message = `請求失敗（HTTP ${res.status}）`;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
      }
    } catch {
      /* 非 JSON 回應（例如 nginx 的 413）沿用預設訊息 */
      if (res.status === 413) {
        code = "FILE_TOO_LARGE";
        message = "檔案過大，超過上傳上限";
      }
    }
    throw new ApiError(code, message, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export interface CreateInput {
  /** 音檔、逐字稿檔案、貼上的逐字稿三者擇一 */
  audio?: File;
  transcriptFile?: File;
  transcriptText?: string;
  title: string;
  meetingDate: string;
  participants: string;
  keepAudio: boolean;
  summarize: boolean;
}

export function createMeeting(input: CreateInput): Promise<{ id: string; status: Status }> {
  const fd = new FormData();
  if (input.audio) fd.append("file", input.audio, input.audio.name);
  if (input.transcriptFile) fd.append("transcript_file", input.transcriptFile, input.transcriptFile.name);
  if (input.transcriptText) fd.append("transcript_text", input.transcriptText);
  fd.append("title", input.title);
  fd.append("meeting_date", input.meetingDate);
  fd.append("participants", input.participants);
  fd.append("keep_audio", String(input.keepAudio));
  fd.append("summarize", String(input.summarize));
  return request("/api/meetings", { method: "POST", body: fd });
}

const enc = encodeURIComponent;
const json = (body: unknown): RequestInit => ({
  method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export const getMeeting = (id: string) => request<Meeting>(`/api/meetings/${enc(id)}`);
export const listMeetings = (p: { limit: number; offset: number; status?: string }) =>
  request<{ items: MeetingListItem[]; total: number }>(
    `/api/meetings?limit=${p.limit}&offset=${p.offset}${p.status ? `&status=${enc(p.status)}` : ""}`);
export const updateMeeting = (id: string, body: { title: string; meeting_date: string; participants: string }) =>
  request<{ id: string }>(`/api/meetings/${enc(id)}`, json(body));
export const deleteMeeting = (id: string) => request<void>(`/api/meetings/${enc(id)}`, { method: "DELETE" });
export const deleteAudio = (id: string) => request<{ id: string }>(`/api/meetings/${enc(id)}/audio`, { method: "DELETE" });
export const retryMeeting = (id: string) =>
  request<{ id: string; status: Status }>(`/api/meetings/${enc(id)}/retry`, { method: "POST" });
export const summarizeMeeting = (id: string) =>
  request<{ id: string; status: Status }>(`/api/meetings/${enc(id)}/summarize`, { method: "POST" });
export const setActionDone = (id: string, itemId: number, isDone: boolean) =>
  request<ActionItem>(`/api/meetings/${enc(id)}/action-items/${itemId}`, json({ is_done: isDone }));
export const getHealth = () => request<{ status: string; llm_configured: boolean; stt_model: string }>("/api/health");

export const exportUrl = (id: string) => `/api/meetings/${enc(id)}/export.md`;
export const transcriptUrl = (id: string, kind: "txt" | "srt", timestamps = true) =>
  `/api/meetings/${enc(id)}/transcript.${kind}${kind === "txt" ? `?timestamps=${timestamps}` : ""}`;
