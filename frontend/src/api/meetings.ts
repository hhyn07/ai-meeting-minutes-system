/** 基線（v0.3）的 API 呼叫。新模組把自己的呼叫放在 modules/<模組>/api.ts，不要加在這裡。 */
import { enc, jsonBody, request } from "./http";
import type { ActionItem, Health, Meeting, MeetingListItem, Status } from "./types";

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

export const getMeeting = (id: string) => request<Meeting>(`/api/meetings/${enc(id)}`);
export const listMeetings = (p: { limit: number; offset: number; status?: string }) =>
  request<{ items: MeetingListItem[]; total: number }>(
    `/api/meetings?limit=${p.limit}&offset=${p.offset}${p.status ? `&status=${enc(p.status)}` : ""}`);
export const updateMeeting = (id: string, body: { title: string; meeting_date: string; participants: string }) =>
  request<{ id: string }>(`/api/meetings/${enc(id)}`, jsonBody("PATCH", body));
export const deleteMeeting = (id: string) => request<void>(`/api/meetings/${enc(id)}`, { method: "DELETE" });
export const deleteAudio = (id: string) => request<{ id: string }>(`/api/meetings/${enc(id)}/audio`, { method: "DELETE" });
export const retryMeeting = (id: string) =>
  request<{ id: string; status: Status }>(`/api/meetings/${enc(id)}/retry`, { method: "POST" });
export const summarizeMeeting = (id: string) =>
  request<{ id: string; status: Status }>(`/api/meetings/${enc(id)}/summarize`, { method: "POST" });
export const setActionDone = (id: string, itemId: number, isDone: boolean) =>
  request<ActionItem>(`/api/meetings/${enc(id)}/action-items/${itemId}`, jsonBody("PATCH", { is_done: isDone }));
export const getHealth = () => request<Health>("/api/health");

export const exportUrl = (id: string) => `/api/meetings/${enc(id)}/export.md`;
export const transcriptUrl = (id: string, kind: "txt" | "srt", timestamps = true) =>
  `/api/meetings/${enc(id)}/transcript.${kind}${kind === "txt" ? `?timestamps=${timestamps}` : ""}`;
