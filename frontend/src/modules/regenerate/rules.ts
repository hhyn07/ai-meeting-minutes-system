/** M05 的判斷規則（純函式，與後端 services/regenerate.py 對應）。 */
import type { Meeting } from "../../api/types";

type Shape = Pick<Meeting, "status" | "summary" | "error_message"> & { summary_stale?: boolean };

/** 重新生成中：summarizing 且已有摘要（K7）。第一次生成中的 summarizing 沒有摘要，不算。 */
export const isRegenerating = (m: Pick<Shape, "status" | "summary">): boolean =>
  m.status === "summarizing" && m.summary != null;

/** 重新生成失敗的原因（K7：done 時 error_message 非空的唯一例外）；沒有失敗為 null。 */
export const failureOf = (m: Pick<Shape, "status" | "error_message">): string | null =>
  m.status === "done" && typeof m.error_message === "string" && m.error_message.trim() !== "" ? m.error_message : null;

/** 摘要可能過時：逐字稿在摘要產生後被修改過（由後端判斷，前端只讀 summary_stale）。 */
export const isStale = (m: Pick<Shape, "status" | "summary_stale">): boolean =>
  m.status === "done" && m.summary_stale === true;

/** 按鈕停用的原因；可以按則為 null。 */
export function disabledReason(s: { processing: boolean; busy: boolean }): string | null {
  if (s.processing) return "處理中無法重新產生";
  if (s.busy) return "操作進行中，請稍候";
  return null;
}

/** 對話框列出「一定會保留」的內容（K4）。 */
export const KEPT_ITEMS = [
  "你修改過的待辦與決議（標示「已修改」）",
  "你手動新增的待辦與決議",
  "已勾選完成的待辦",
] as const;

export const REWRITE_WARNING = "勾選後，你改過的概要與重點會被新的內容覆蓋；待辦與決議的人工內容仍會保留。";

/** ISO 時間 → 當地時間字串；空值或無法解析回傳 null。 */
export function formatGeneratedAt(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d.toLocaleString("zh-TW", { hour12: false });
}
