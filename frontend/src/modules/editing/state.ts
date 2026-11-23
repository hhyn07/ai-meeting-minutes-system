/**
 * M04：對 Meeting 的不可變更新（純函式）。樂觀更新、伺服器回應、失敗還原都用這些，不直接改傳進來的物件。
 * 找不到項目時原樣回傳（例如伺服器回應到達前使用者已刪除該項）。
 */
import type { ActionItem, Decision, Meeting, Summary, TextItem } from "../../api/types";

export type Kind = "action" | "decision";
type Item = ActionItem | Decision;

const key = (kind: Kind) => (kind === "action" ? "action_items" : "decisions") as "action_items" | "decisions";
const list = (m: Meeting, kind: Kind): Item[] => (m[key(kind)] ?? []) as Item[];
const withList = (m: Meeting, kind: Kind, items: Item[]): Meeting => ({ ...m, [key(kind)]: items });

export const itemsOf = list;

export function replaceItem(m: Meeting, kind: Kind, id: number, next: Item): Meeting {
  const items = list(m, kind);
  return items.some((x) => x.id === id) ? withList(m, kind, items.map((x) => (x.id === id ? next : x))) : m;
}

export function patchItem(m: Meeting, kind: Kind, id: number, fields: Partial<Item>): Meeting {
  const items = list(m, kind);
  return items.some((x) => x.id === id) ? withList(m, kind, items.map((x) => (x.id === id ? { ...x, ...fields } : x))) : m;
}

export function removeItem(m: Meeting, kind: Kind, id: number): Meeting {
  return withList(m, kind, list(m, kind).filter((x) => x.id !== id));
}

/** 插入項目；index 省略＝加到最後。已存在相同 id 時不重複插入。 */
export function insertItem(m: Meeting, kind: Kind, item: Item, index?: number): Meeting {
  const items = list(m, kind);
  if (items.some((x) => x.id === item.id)) return m;
  const at = index === undefined ? items.length : Math.max(0, Math.min(index, items.length));
  return withList(m, kind, [...items.slice(0, at), item, ...items.slice(at)]);
}

export const indexOfItem = (m: Meeting, kind: Kind, id: number): number => list(m, kind).findIndex((x) => x.id === id);

export function patchSummary(m: Meeting, fields: Partial<Summary>): Meeting {
  return m.summary ? { ...m, summary: { ...m.summary, ...fields } } : m;
}

/** key_points 可能是字串（舊資料）或物件（K6）；一律轉成物件。 */
export function normalizePoints(summary: Summary | null | undefined): TextItem[] {
  return (summary?.key_points ?? []).map((p): TextItem =>
    typeof p === "string" ? { text: p, source_idx: null, source_sec: null } : p);
}

/** PATCH /summary 的 key_points 請求內容：整份取代，只送 text 與 source_idx（source_sec 由伺服器依句子回填，K5）。 */
export const pointsPayload = (points: TextItem[]): Array<{ text: string; source_idx: number | null }> =>
  points.map((p) => ({ text: p.text, source_idx: p.source_idx }));
