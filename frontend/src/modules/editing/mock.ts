/**
 * M04 Mock 模式（npm run dev:mock）：沒有後端也能編輯，行為比照後端（狀態檢查、欄位驗證、鎖定、K5 來源回填、錯誤碼）。
 * 資料寫回基線 Mock 的記憶體會議，所以「重新整理後仍在」成立，且 resetMockData() 會一併重置。
 *
 * 取得會議的方式很重要：必須用「註冊當下」的基線 GET 處理器（回傳記憶體裡的物件本身）。其他模組的 Mock 會包裝
 * GET /api/meetings/:id 並回傳**複本**（例：M02 的 open-questions 每次回傳新的 summary 物件），經最上層的 GET
 * 取得再修改，改到的是複本、不會持久。單獨跑單元測試看不出來，只有同時載入全部模組才會發生（E2E 抓到）。
 */
import type { ActionItem, Decision, Meeting, TextItem } from "../../api/types";
import { findMock, MockError, registerMock } from "../../mock/registry";
import {
  checkContent, checkDue, checkKeyPoint, checkOverview, checkOwner, checkTask, LIMITS, planUpdate, type Check,
} from "./rules";
import { normalizePoints } from "./state";

const PROCESSING = new Set(["queued", "transcribing", "summarizing"]);
const bad = (msg: string) => new MockError(422, "VALIDATION_ERROR", msg);
let nextId = 1000;   // 不重複使用 id（與後端 AUTOINCREMENT 相同）

type Getter = (id: string) => Promise<Meeting>;

/** 以註冊當下的基線 GET 處理器建立取得函式；找不到基線處理器（沒有載入基線 Mock）就回傳 null，不覆蓋任何端點。 */
function makeGetter(): Getter | null {
  const base = findMock("GET", "/api/meetings/_")?.handler;
  if (!base) return null;
  return async (id) => {
    const path = `/api/meetings/${encodeURIComponent(id)}`;
    const m = await base({ method: "GET", path, params: { id }, query: new URLSearchParams(), body: undefined });
    return m as Meeting;   // 找不到時基線處理器丟 MockError(404)
  };
}

async function editable(get: Getter, id: string): Promise<Meeting> {
  const m = await get(id);
  if (PROCESSING.has(m.status)) throw new MockError(409, "INVALID_STATE", "會議處理中，無法編輯");
  if (m.status !== "done") throw new MockError(409, "INVALID_STATE", "會議尚未完成");
  return m;
}

const obj = (body: unknown): Record<string, unknown> => {
  if (typeof body !== "object" || body === null || Array.isArray(body)) throw bad("請求內容必須是 JSON 物件");
  return body as Record<string, unknown>;
};
const only = (b: Record<string, unknown>, allowed: string[]) => {
  for (const k of Object.keys(b)) if (!allowed.includes(k)) throw bad(`請求含有不支援的欄位（可用：${[...allowed].sort().join("、")}）`);
};
function val<T>(c: Check<T>): T {
  if (!c.ok) throw bad(`欄位不合法：${c.error}`);
  return c.value;
}
const str = (v: unknown, field: string): string => {
  if (typeof v !== "string") throw bad(`欄位 ${field} 不合法：必須是文字`);
  return v;
};

function flags<T extends ActionItem | Decision>(item: T): T {
  return { edited_by_user: false, is_new: false, origin: "ai", ...item } as T;
}

function applyPlan<T extends ActionItem | Decision>(kind: "action" | "decision", item: T, changes: Record<string, unknown>): T {
  const plan = planUpdate(kind, item, changes);
  return plan ? Object.assign(item, plan) : item;
}

function findItem<T extends { id: number }>(list: T[] | null | undefined, id: string, label: string): T {
  const item = (list ?? []).find((x) => x.id === Number(id));
  if (!item) throw new MockError(404, "NOT_FOUND", `找不到這個${label}`);
  return item;
}

export function registerEditingMock(): void {
  const get = makeGetter();
  if (!get) return;
  registerMock("PATCH", "/api/meetings/:id/summary", async ({ params, body }) => {
    const m = await editable(get, params.id);
    const b = obj(body);
    only(b, ["overview", "key_points"]);
    if (!("overview" in b) && !("key_points" in b)) throw bad("沒有要修改的欄位（可修改 overview、key_points）");
    const s = m.summary;
    if (!s) throw new MockError(404, "NOT_FOUND", "找不到摘要");
    const overview = "overview" in b ? val(checkOverview(str(b.overview, "overview"))) : s.overview;
    let points = normalizePoints(s);
    const before = points;
    if ("key_points" in b) {
      const raw = b.key_points;
      if (!Array.isArray(raw)) throw bad("欄位 key_points 不合法：必須是陣列");
      if (raw.length < LIMITS.keyPointsMin || raw.length > LIMITS.keyPointsMax) {
        throw bad(`欄位 key_points 不合法：需為 ${LIMITS.keyPointsMin} 到 ${LIMITS.keyPointsMax} 項`);
      }
      points = raw.map((p): TextItem => {
        const o = obj(p);
        only(o, ["text", "source_idx", "source_sec"]);
        const idx = o.source_idx ?? null;
        if (idx !== null && (typeof idx !== "number" || !Number.isInteger(idx) || idx < 0)) throw bad("欄位 key_points 不合法：source_idx 必須是 0 以上的整數或 null");
        const seg = idx === null ? null : m.transcript.find((t) => t.idx === idx);
        if (idx !== null && !seg) throw bad(`欄位 key_points 不合法：來源句編號 ${idx} 不存在`);
        return { text: val(checkKeyPoint(str(o.text, "text"))), source_idx: idx,
          source_sec: seg ? (m.has_timestamps ? seg.start_sec : 0) : null };   // K5：秒數依該句 start_sec
      });
    }
    const same = (a: TextItem[], c: TextItem[]) => a.length === c.length && a.every((p, i) => p.text === c[i].text && p.source_idx === c[i].source_idx);
    if (overview !== s.overview || !same(points, before)) {
      s.overview = overview;
      s.key_points = points;
      s.edited_by_user = true;
    }
    return { overview: s.overview, key_points: normalizePoints(s), open_questions: (s as { open_questions?: TextItem[] }).open_questions ?? [], edited_by_user: Boolean(s.edited_by_user) };
  });

  registerMock("POST", "/api/meetings/:id/action-items", async ({ params, body }) => {
    const m = await editable(get, params.id);
    const b = obj(body);
    only(b, ["task", "owner", "due", "due_date"]);
    const due = b.due == null ? null : val(checkDue(str(b.due, "due")));
    const item: ActionItem = {
      id: ++nextId, task: val(checkTask(str(b.task, "task"))),
      owner: b.owner == null ? "未指定" : val(checkOwner(str(b.owner, "owner"))), due, due_date: null,
      is_done: false, source_idx: null, source_sec: null, edited_by_user: false, is_new: false, origin: "manual",
    };
    m.action_items = [...(m.action_items ?? []), item];
    return [201, item];
  });

  registerMock("PATCH", "/api/meetings/:id/action-items/:item", async ({ params, body }) => {
    const m = await editable(get, params.id);
    const b = obj(body);
    only(b, ["task", "owner", "due", "due_date", "is_done", "is_new"]);
    if (Object.keys(b).length === 0) throw bad("沒有要修改的欄位");
    const changes: Record<string, unknown> = {};
    if ("task" in b) changes.task = val(checkTask(str(b.task, "task")));
    if ("owner" in b) changes.owner = b.owner === null ? "未指定" : val(checkOwner(str(b.owner, "owner")));
    if ("due" in b) changes.due = b.due === null ? null : val(checkDue(str(b.due, "due")));
    if ("due_date" in b) {
      if (b.due_date !== null && !(typeof b.due_date === "string" && /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(b.due_date) && !Number.isNaN(Date.parse(b.due_date)))) {
        throw bad("欄位 due_date 不合法：格式需為 YYYY-MM-DD 或 null");
      }
      changes.due_date = b.due_date;
    }
    if ("is_done" in b) {
      if (typeof b.is_done !== "boolean") throw bad("欄位 is_done 不合法：必須是 true 或 false");
      changes.is_done = b.is_done;
    }
    if ("is_new" in b) {
      if (b.is_new !== false) throw bad("欄位 is_new 不合法：只能設為 false（確認這個新項目）");
      changes.is_new = false;
    }
    const item = flags(findItem(m.action_items, params.item, "待辦"));
    m.action_items = (m.action_items ?? []).map((x) => (x.id === item.id ? item : x));
    return applyPlan("action", item, changes);
  });

  registerMock("DELETE", "/api/meetings/:id/action-items/:item", async ({ params }) => {
    const m = await editable(get, params.id);
    const item = findItem(m.action_items, params.item, "待辦");
    m.action_items = (m.action_items ?? []).filter((x) => x.id !== item.id);
    return new Response(null, { status: 204 });
  });

  registerMock("POST", "/api/meetings/:id/decisions", async ({ params, body }) => {
    const m = await editable(get, params.id);
    const b = obj(body);
    only(b, ["content"]);
    const item: Decision = { id: ++nextId, content: val(checkContent(str(b.content, "content"))), source_idx: null, source_sec: null,
      edited_by_user: false, is_new: false, origin: "manual" };
    m.decisions = [...(m.decisions ?? []), item];
    return [201, item];
  });

  registerMock("PATCH", "/api/meetings/:id/decisions/:item", async ({ params, body }) => {
    const m = await editable(get, params.id);
    const b = obj(body);
    only(b, ["content", "is_new"]);
    if (Object.keys(b).length === 0) throw bad("沒有要修改的欄位");
    const changes: Record<string, unknown> = {};
    if ("content" in b) changes.content = val(checkContent(str(b.content, "content")));
    if ("is_new" in b) {
      if (b.is_new !== false) throw bad("欄位 is_new 不合法：只能設為 false（確認這個新項目）");
      changes.is_new = false;
    }
    const item = flags(findItem(m.decisions, params.item, "決議"));
    m.decisions = (m.decisions ?? []).map((x) => (x.id === item.id ? item : x));
    return applyPlan("decision", item, changes);
  });

  registerMock("DELETE", "/api/meetings/:id/decisions/:item", async ({ params }) => {
    const m = await editable(get, params.id);
    const item = findItem(m.decisions, params.item, "決議");
    m.decisions = (m.decisions ?? []).filter((x) => x.id !== item.id);
    return new Response(null, { status: 204 });
  });
}

registerEditingMock();
