/**
 * M04 人工編輯：欄位驗證與鎖定規則（純函式，與後端 backend/app/services/edit_rules.py 逐項對應）。
 *
 * 前端先檢查只是為了即時回饋；**以後端為準**（後端仍會驗證並可能回 422，畫面會顯示它的訊息）。
 * 長度以 Unicode 碼位計算（[...s].length），與後端 Python 的 len() 一致——不用 s.length（UTF-16，emoji 算 2）。
 */
import type { ActionItem, Decision } from "../../api/types";

export const UNASSIGNED = "未指定";
export const LIMITS = {
  overview: 2000, task: 500, content: 500, owner: 50, due: 50, keyPointText: 500, keyPointsMin: 1, keyPointsMax: 7,
} as const;

export type Check<T = string> = { ok: true; value: T } | { ok: false; error: string };

export const chars = (s: string): number => [...s].length;

// C0／C1 控制字元（保留 \t \n \r，另行處理）
// eslint-disable-next-line no-control-regex
const CONTROL = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g;

/** 單行文字：移除控制字元、內部換行與 Tab 改成空白、頭尾空白去除（與後端 single_line 相同）。 */
export function singleLine(s: string): string {
  return s.replace(CONTROL, "").replace(/\s*(?:\r\n|[\r\n\u2028\u2029])+\s*/g, " ").replace(/\t/g, " ").trim();
}

/** 多行文字（概要）：移除控制字元、換行統一為 \n、頭尾空白去除。 */
export function multiLine(s: string): string {
  return s.replace(CONTROL, "").replace(/\r\n|[\r\u2028\u2029]/g, "\n").trim();
}

function required(label: string, raw: string, max: number, multiline = false): Check {
  const value = multiline ? multiLine(raw) : singleLine(raw);
  if (value === "") return { ok: false, error: `${label}不可空白` };
  if (chars(value) > max) return { ok: false, error: `${label}不可超過 ${max} 字（目前 ${chars(value)} 字）` };
  return { ok: true, value };
}

export const checkOverview = (raw: string): Check => required("概要", raw, LIMITS.overview, true);
export const checkTask = (raw: string): Check => required("事項", raw, LIMITS.task);
export const checkContent = (raw: string): Check => required("決議內容", raw, LIMITS.content);
export const checkKeyPoint = (raw: string): Check => required("重點", raw, LIMITS.keyPointText);

/** 負責人：空白＝「未指定」；最多 50 字。 */
export function checkOwner(raw: string): Check {
  const value = singleLine(raw);
  if (value === "") return { ok: true, value: UNASSIGNED };
  if (chars(value) > LIMITS.owner) return { ok: false, error: `負責人不可超過 ${LIMITS.owner} 字` };
  return { ok: true, value };
}

/** 期限字樣：空白＝沒有期限（null）；最多 50 字。 */
export function checkDue(raw: string): Check<string | null> {
  const value = singleLine(raw);
  if (value === "") return { ok: true, value: null };
  if (chars(value) > LIMITS.due) return { ok: false, error: `期限不可超過 ${LIMITS.due} 字` };
  return { ok: true, value };
}

/** K4：edited_by_user 或 origin = manual ＝ 鎖定（重新生成時原樣保留）。 */
export function isLocked(item: { edited_by_user?: boolean; origin?: string }): boolean {
  return Boolean(item.edited_by_user) || item.origin === "manual";
}

export const isManual = (item: { origin?: string }): boolean => item.origin === "manual";

// ---------- 鎖定計畫（與後端 plan_update 相同；樂觀更新與 Mock 共用） ----------

type Row = Partial<ActionItem> & Partial<Decision>;
const CONTENT: Record<"action" | "decision", readonly string[]> = {
  action: ["owner", "task", "due", "due_date"], decision: ["content"],
};

/**
 * 決定 PATCH 要寫入哪些欄位；沒有任何「實際差異」回傳 null。
 * - 內容欄位值真的不同 → 寫入並 edited_by_user = true（鎖定）。
 * - 只改 is_done、或只確認 is_new → 不鎖定。任何實際變更都清除 is_new。
 */
export function planUpdate(
  kind: "action" | "decision", current: Row, changes: Record<string, unknown>,
): Record<string, unknown> | null {
  const sets: Record<string, unknown> = {};
  const cur = current as Record<string, unknown>;
  for (const f of CONTENT[kind]) if (f in changes && changes[f] !== (cur[f] ?? null)) sets[f] = changes[f];
  const contentChanged = Object.keys(sets).length > 0;
  if (kind === "action" && "is_done" in changes && changes.is_done !== Boolean(current.is_done)) sets.is_done = changes.is_done;
  const confirm = "is_new" in changes && Boolean(current.is_new);
  if (Object.keys(sets).length === 0 && !confirm) return null;
  if (current.is_new) sets.is_new = false;
  if (contentChanged) sets.edited_by_user = true;
  return sets;
}
