/**
 * API 回應的共用型別（規格書 v1.1 §3.3）。
 *
 * 模組要加欄位時，以 TypeScript 介面合併擴充，**不要修改本檔**（K8）：
 *
 *   declare module "../../api/types" {
 *     interface Meeting { summary_stale?: boolean }
 *   }
 */

export type Status = "queued" | "transcribing" | "summarizing" | "transcribed" | "done" | "failed";
export type Stage = "transcribing" | "summarizing";

export interface Segment { idx: number; start_sec: number; end_sec: number; speaker: string | null; text: string }

/** 來源參照（K5）。source_sec 為 null＝來源未確認；source_idx 為 null 但有 source_sec＝P0 舊資料，只顯示時間 */
export interface SourceRef { source_idx: number | null; source_sec: number | null }

export interface ActionItem extends SourceRef {
  id: number; owner: string; task: string; due: string | null; is_done: boolean;
}
export interface Decision extends SourceRef { id: number; content: string }

/** 重點、待確認事項的物件形狀（K6）。 */
export interface TextItem extends SourceRef { text: string }

/** key_points：後端 S0-A PR 5b 之前回傳字串，之後回傳物件（K6）；前端兩種都要接受。 */
export interface Summary { overview: string; key_points: Array<string | TextItem> }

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
  /** 會議類型模板 id（K1；S0-A PR 5a 起由後端回傳） */
  template?: string;
  /** 示範會議（K1，M06 寫入） */
  is_demo?: boolean;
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
  input_type: "audio" | "transcript"; transcript_complete: boolean; is_demo?: boolean;
  action_total: number; action_done: number; created_at: string;
}

export interface Health {
  status: string;
  version: string;
  llm_configured: boolean;
  /** S0-A PR 5a：true＝FAKE_LLM 開發開關開啟，結果是固定樣本 */
  fake_llm?: boolean;
  stt_provider: string;
  stt_model: string;
  summary_model: string;
}
