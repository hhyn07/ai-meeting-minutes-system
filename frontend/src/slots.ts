/**
 * 前端槽位登記處（契約 K8，規格書 v1.1 §3.3、§3.4）。
 *
 * 模組在 modules/<模組>/index.ts 呼叫 registerSlot() 把自己的元件放進畫面，不必修改任何共用檔。
 *
 * 項目格式：{ id, order, priority?, when?, ...各槽位自己的欄位 }
 * - order：由小到大排序（同 order 依 id 排序，結果固定）。
 * - 覆蓋：同一個槽位裡 id 相同的項目，priority 較高者勝出（預設 0）。用來讓模組換掉基線區塊
 *   （例：M04 以可編輯版覆蓋 result.summary.sections 的 actions）。
 *   同 id 同 priority 是登記錯誤：開發模式丟例外，正式版只記錄並保留先登記的。
 * - when(ctx)：回傳 false 時這次不顯示（例：只在有音檔時顯示播放器）。出錯視為 false。
 */
import type { ComponentType } from "react";
import type { Meeting, MeetingListItem, SourceRef } from "./api/types";

interface Base<C> {
  id: string;
  order: number;
  priority?: number;
  when?: (ctx: C) => boolean;
}

/** 放元件的槽位。Props 是 <Slot> 傳給元件的內容。 */
export interface ComponentSlot<P, C = P> extends Base<C> {
  component: ComponentType<P>;
}

export interface NavLinkItem extends Base<void> {
  to: string;
  label: string;
}

export interface RouteItem extends Base<void> {
  path: string;
  component: ComponentType;
}

/** 來源跳轉處理器（result.jumpHandlers）：依 order 全部執行。 */
export interface JumpHandlerItem extends Base<{ meeting: Meeting }> {
  handle: (src: SourceRef, ctx: { meeting: Meeting }) => void;
}

/** 傳給 list.rowBadges 等「單場會議」槽位的內容 */
export interface MeetingProps { meeting: Meeting }

/**
 * 全部槽位與各自的項目型別。新增槽位要走契約變更（§8.3），不在這裡隨意加。
 * result.* 的元件會從 ResultContext 取得 meeting 等資料（S0-B PR 2 起），所以 props 為空。
 */
export interface SlotMap {
  "nav.links": NavLinkItem;
  routes: RouteItem;
  "list.filters": ComponentSlot<Record<string, never>, void>;
  "list.rowBadges": ComponentSlot<{ meeting: MeetingListItem }>;
  "list.empty": ComponentSlot<Record<string, never>, void>;
  "new.inputTabs": ComponentSlot<Record<string, never>, void>;
  "new.options": ComponentSlot<Record<string, never>, void>;
  "result.banner": ComponentSlot<MeetingProps>;
  "result.topbar": ComponentSlot<MeetingProps>;
  "result.headerActions": ComponentSlot<MeetingProps>;
  "result.exportMenu": ComponentSlot<MeetingProps>;
  "result.summary.sections": ComponentSlot<MeetingProps>;
  "result.transcript.toolbar": ComponentSlot<MeetingProps>;
  "result.transcript.row": ComponentSlot<MeetingProps & { segment: Meeting["transcript"][number] }>;
  "result.jumpHandlers": JumpHandlerItem;
  "result.item.extraFields": ComponentSlot<MeetingProps & { item: unknown; kind: "action" | "decision" }>;
}

export type SlotName = keyof SlotMap;

type AnyItem = Base<never>;

const registry = new Map<SlotName, AnyItem[]>();

const isDev = (): boolean => {
  try {
    return Boolean(import.meta.env?.DEV);
  } catch {
    return false;
  }
};

/** 登記一個項目。同一個物件重複登記不算衝突（熱更新、測試重跑時會發生）。 */
export function registerSlot<K extends SlotName>(name: K, item: SlotMap[K]): void {
  const list = registry.get(name) ?? [];
  if (list.includes(item as AnyItem)) return;
  const prio = item.priority ?? 0;
  const clash = list.find((x) => x.id === item.id && (x.priority ?? 0) === prio);
  if (clash) {
    const msg = `槽位 ${name} 的項目 "${item.id}" 已有相同 priority（${prio}）的登記；要覆蓋請用較高的 priority`;
    if (isDev()) throw new Error(msg);
    console.error(msg);
    return;
  }
  list.push(item as AnyItem);
  registry.set(name, list);
}

/**
 * 取得要顯示的項目：同 id 取 priority 最高者 → 依 when(ctx) 過濾 → 依 order、id 排序。
 */
export function getSlotItems<K extends SlotName>(
  name: K,
  ctx?: SlotMap[K] extends Base<infer C> ? C : never,
): SlotMap[K][] {
  const best = new Map<string, AnyItem>();
  for (const it of registry.get(name) ?? []) {
    const cur = best.get(it.id);
    if (!cur || (it.priority ?? 0) > (cur.priority ?? 0)) best.set(it.id, it);
  }
  const visible = [...best.values()].filter((it) => {
    if (!it.when) return true;
    try {
      return Boolean((it.when as (c: unknown) => boolean)(ctx));
    } catch (e) {
      console.error(`槽位 ${name} 的項目 "${it.id}" 的 when() 發生錯誤，這次不顯示`, e);
      return false;
    }
  });
  visible.sort((a, b) => a.order - b.order || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  return visible as unknown as SlotMap[K][];
}

/** 測試用：清空或還原登記狀態。 */
export function _snapshotSlots(): Map<SlotName, AnyItem[]> {
  return new Map([...registry].map(([k, v]) => [k, [...v]]));
}

export function _restoreSlots(saved: Map<SlotName, AnyItem[]>): void {
  registry.clear();
  for (const [k, v] of saved) registry.set(k, [...v]);
}
