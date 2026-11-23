/** M04 的 API 呼叫（規格書 §5.6）。錯誤一律是 ApiError（統一格式，K10），訊息可直接顯示給使用者。 */
import { enc, jsonBody, request } from "../../api/http";
import type { ActionItem, Decision, Summary } from "../../api/types";

declare module "../../api/types" {
  interface ActionItem {
    /** K1：YYYY-MM-DD；日期選擇器由 M13b 提供，M04 只負責 API 驗證 */
    due_date?: string | null;
    /** K4：人工修改過（鎖定） */
    edited_by_user?: boolean;
    /** M05 重新生成新增的項目；使用者編輯、勾選或確認後變 false */
    is_new?: boolean;
    /** 手動新增＝manual（鎖定、沒有來源，K5） */
    origin?: "ai" | "manual";
  }
  interface Decision {
    edited_by_user?: boolean;
    is_new?: boolean;
    origin?: "ai" | "manual";
  }
  interface Summary {
    /** K4：概要或重點被人工改過（重新生成時預設保留） */
    edited_by_user?: boolean;
  }
}

const base = (id: string) => `/api/meetings/${enc(id)}`;

export interface SummaryPatch { overview?: string; key_points?: Array<{ text: string; source_idx: number | null }> }
export interface ActionFields { task: string; owner: string; due: string | null }
export type ActionPatch = Partial<ActionFields> & { due_date?: string | null; is_done?: boolean; is_new?: false };

export const patchSummary = (id: string, body: SummaryPatch) =>
  request<Summary>(`${base(id)}/summary`, jsonBody("PATCH", body));

export const createAction = (id: string, body: ActionFields) =>
  request<ActionItem>(`${base(id)}/action-items`, jsonBody("POST", body));
export const patchAction = (id: string, itemId: number, body: ActionPatch) =>
  request<ActionItem>(`${base(id)}/action-items/${itemId}`, jsonBody("PATCH", body));
export const deleteAction = (id: string, itemId: number) =>
  request<void>(`${base(id)}/action-items/${itemId}`, { method: "DELETE" });

export const createDecision = (id: string, body: { content: string }) =>
  request<Decision>(`${base(id)}/decisions`, jsonBody("POST", body));
export const patchDecision = (id: string, itemId: number, body: { content?: string; is_new?: false }) =>
  request<Decision>(`${base(id)}/decisions/${itemId}`, jsonBody("PATCH", body));
export const deleteDecision = (id: string, itemId: number) =>
  request<void>(`${base(id)}/decisions/${itemId}`, { method: "DELETE" });
