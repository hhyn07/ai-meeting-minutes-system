/**
 * M05 Mock 模式（npm run dev:mock）：POST /api/meetings/:id/regenerate，行為比照後端——
 * 狀態與錯誤碼（404 → 409 → 422 的順序）、done → summarizing → done、期間 GET 仍回傳既有內容（O-4）、
 * 人工內容保留（K4：鎖定項、手動項、已完成項不動）、新項目 is_new、失敗時資料不動且 error_message 有原因（K7）。
 *
 * 模擬的「LLM 結果」是固定的：既有的 AI 項目都視為「對得上」（內容不變），另外新增一條待辦與一條決議（標「新」），
 * 並刷新待確認事項。會議標題含「[重新產生失敗]」時模擬 LLM 失敗。
 *
 * 取得會議用 baseline 的 liveMockMeeting()（記憶體中的物件本身），不經 GET 處理器：其他模組的 Mock 會把
 * GET 包成回傳複本（例：M02），改複本不會持久（M04 mock.ts 檔頭有同樣的說明）。
 */
import type { ActionItem, Decision, Meeting, TextItem } from "../../api/types";
import { doneMeeting } from "../../mock/fixtures";
import { liveMockMeeting } from "../../mock/baseline";
import { MockError, registerMock } from "../../mock/registry";

const PROCESSING = new Set(["queued", "transcribing", "summarizing"]);
export const FAIL_MARK = "[重新產生失敗]";
export const MOCK_FAILURE_MESSAGE = "Gemini 額度或速率已達上限（HTTP 429）";
export const MOCK_NEW_TASK = "確認會議室預約";
export const MOCK_NEW_DECISION = "每週五固定檢討進度";
const SUFFIX = "（重新產生）";

const pending = new Map<string, boolean>();     // 會議 id → rewrite_summary
let nextId = 5000;

const live = (id: string): Meeting => {
  const m = liveMockMeeting(id);
  if (!m) throw new MockError(404, "NOT_FOUND", "找不到這場會議");
  return m;
};

/** 與後端 services/regenerate.parse_request 相同的驗證與訊息。 */
export function parseBody(body: unknown): boolean {
  if (body === undefined || body === null) return false;
  if (typeof body !== "object" || Array.isArray(body)) throw new MockError(422, "VALIDATION_ERROR", "請求內容必須是 JSON 物件");
  const b = body as Record<string, unknown>;
  if (Object.keys(b).some((k) => k !== "rewrite_summary")) {
    throw new MockError(422, "VALIDATION_ERROR", "請求含有不支援的欄位（可用：rewrite_summary）");
  }
  const v = "rewrite_summary" in b ? b.rewrite_summary : false;
  if (typeof v !== "boolean") throw new MockError(422, "VALIDATION_ERROR", "欄位 rewrite_summary 不合法：必須是 true 或 false");
  return v;
}

/** 模擬 LLM 完成：套用合併結果。失敗則資料不動、狀態回 done、error_message 寫原因（K7）。 */
export function finishMockRegeneration(id: string): void {
  const rewrite = pending.get(id);
  pending.delete(id);
  const m = liveMockMeeting(id);
  if (!m || rewrite === undefined || m.status !== "summarizing" || !m.summary) return;

  if (m.title.includes(FAIL_MARK)) {
    m.status = "done";
    m.error_message = MOCK_FAILURE_MESSAGE;
    return;
  }

  const s = m.summary;
  if (!s.edited_by_user || rewrite) {          // 沒有人工版本，或使用者要求一併重寫
    s.overview = `${doneMeeting.summary!.overview}${SUFFIX}`;
    s.key_points = structuredClone(doneMeeting.summary!.key_points);
    s.edited_by_user = false;
  }
  (s as { open_questions?: TextItem[] }).open_questions = [{ text: "重新產生後的待確認事項", source_idx: 3, source_sec: 20 }];

  const actions: ActionItem[] = m.action_items ?? [];
  if (!actions.some((a) => a.task === MOCK_NEW_TASK)) {
    actions.push({ id: ++nextId, owner: "未指定", task: MOCK_NEW_TASK, due: null, due_date: null, is_done: false,
      source_idx: 1, source_sec: 5, edited_by_user: false, is_new: true, origin: "ai" });
  }
  m.action_items = actions;
  const decisions: Decision[] = m.decisions ?? [];
  if (!decisions.some((d) => d.content === MOCK_NEW_DECISION)) {
    decisions.push({ id: ++nextId, content: MOCK_NEW_DECISION, source_idx: 0, source_sec: 0,
      edited_by_user: false, is_new: true, origin: "ai" });
  }
  m.decisions = decisions;

  m.status = "done";
  m.error_message = null;
  m.summary_stale = false;
  m.generated_at = new Date().toISOString();
}

export interface RegenerateMockOptions {
  /** 幾毫秒後自動完成；null＝不自動完成（測試手動呼叫 finishMockRegeneration） */
  autoFinishMs?: number | null;
}

export function registerRegenerateMock({ autoFinishMs = 1500 }: RegenerateMockOptions = {}): void {
  pending.clear();
  registerMock("POST", "/api/meetings/:id/regenerate", ({ params, body }) => {
    const m = live(params.id);
    if (PROCESSING.has(m.status)) throw new MockError(409, "INVALID_STATE", "會議處理中，無法重新產生");
    if (m.status === "transcribed") throw new MockError(409, "INVALID_STATE", "這場會議還沒有摘要，請先「產生摘要」");
    if (m.status === "failed" && m.summary) throw new MockError(409, "INVALID_STATE", "這場會議失敗時已有摘要內容，請改按「重試」");
    if (!m.summary && m.status !== "failed") throw new MockError(409, "INVALID_STATE", "這場會議目前沒有可重新產生的摘要");
    const rewrite = parseBody(body);
    if (m.status === "failed") {                        // failed 且沒有摘要：等同重試（與基線的 retry Mock 相同）
      Object.assign(m, structuredClone({
        status: "done", failed_stage: null, error_message: null,
        summary: doneMeeting.summary, action_items: doneMeeting.action_items, decisions: doneMeeting.decisions,
      }));
      return [202, { id: m.id, status: "queued" }];
    }
    m.status = "summarizing";
    pending.set(m.id, rewrite);
    if (autoFinishMs !== null) setTimeout(() => finishMockRegeneration(m.id), autoFinishMs);
    return [202, { id: m.id, status: "summarizing" }];
  });
}

registerRegenerateMock();
