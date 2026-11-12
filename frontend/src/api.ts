export type Status = "queued" | "transcribing" | "summarizing" | "done" | "failed";

export interface Segment { idx: number; start_sec: number; end_sec: number; speaker: string | null; text: string }
export interface ActionItem { owner: string; task: string; due: string | null; source_sec: number }
export interface Decision { content: string; source_sec: number }
export interface Summary { overview: string; key_points: string[] }

export interface Meeting {
  id: string;
  title: string;
  meeting_date: string;
  participants: string[];
  duration_sec: number | null;
  status: Status;
  failed_stage: "transcribing" | "summarizing" | null;
  error_message: string | null;
  transcript?: Segment[] | null;
  summary?: Summary | null;
  action_items?: ActionItem[] | null;
  decisions?: Decision[] | null;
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
  return (await res.json()) as T;
}

export interface CreateInput {
  file: File;
  title: string;
  meetingDate: string;
  participants: string;
}

export function createMeeting(input: CreateInput): Promise<{ id: string; status: Status }> {
  const fd = new FormData();
  fd.append("file", input.file, input.file.name);
  fd.append("title", input.title);
  fd.append("meeting_date", input.meetingDate);
  fd.append("participants", input.participants);
  return request("/api/meetings", { method: "POST", body: fd });
}

export const getMeeting = (id: string) => request<Meeting>(`/api/meetings/${encodeURIComponent(id)}`);
export const retryMeeting = (id: string) =>
  request<{ id: string; status: Status }>(`/api/meetings/${encodeURIComponent(id)}/retry`, { method: "POST" });
export const getHealth = () => request<{ status: string; stt_ready: boolean }>("/api/health");
export const exportUrl = (id: string) => `/api/meetings/${encodeURIComponent(id)}/export.md`;
