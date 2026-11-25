/**
 * 基線（v0.3 端點）的假後端：記憶體裡的會議資料，行為比照後端（狀態檢查、錯誤碼、409 訊息）。
 * 只供前端開發與示範；不做語音轉文字，貼上的逐字稿會直接變成「完成」並套用固定摘要。
 */
import type { ActionItem, Meeting, Segment } from "../api/types";
import { doneMeeting, fixtureMeetings, longMeeting, toListItem } from "./fixtures";
import { MockError, registerMock } from "./registry";

const PROCESSING = new Set(["queued", "transcribing", "summarizing"]);
let db = new Map<string, Meeting>();
let seq = 0;

/** 回到初始的 fixtures（測試與「重新載入頁面」時用）。 */
export function resetMockData(): void {
  db = new Map([...fixtureMeetings, longMeeting].map((m) => [m.id, structuredClone(m)]));
  seq = 0;
}

/** 記憶體中「活的」會議物件（不經 GET 處理器，所以不受其他模組 Mock 包裝成複本的影響）。找不到回傳 undefined。 */
export function liveMockMeeting(id: string): Meeting | undefined {
  return db.get(id);
}

function need(id: string): Meeting {
  const m = db.get(id);
  if (!m) throw new MockError(404, "NOT_FOUND", "找不到這場會議");
  return m;
}

function idle(m: Meeting, action: string): void {
  if (PROCESSING.has(m.status)) throw new MockError(409, "INVALID_STATE", `會議處理中，無法${action}`);
}

function parsePasted(text: string): Segment[] {
  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  return lines.map((line, idx) => {
    const t = /^\[?(\d{1,2}):(\d{2})\]?\s*(.*)$/.exec(line);
    const start = t ? Number(t[1]) * 60 + Number(t[2]) : 0;
    const rest = t ? t[3] : line;
    const sp = /^([^\s：:]{1,20})[：:]\s*(.+)$/.exec(rest);
    return { idx, start_sec: start, end_sec: start, speaker: sp ? sp[1] : null, text: sp ? sp[2] : rest };
  });
}

export function registerBaselineMocks(): void {
  resetMockData();

  registerMock("GET", "/api/health", () => ({
    status: "ok", version: "mock", llm_configured: true, fake_llm: false, mock: true,
    stt_provider: "mock", stt_model: "mock", summary_model: "mock",
  }));

  registerMock("GET", "/api/meetings", ({ query }) => {
    const status = query.get("status");
    const limit = Number(query.get("limit") ?? 20);
    const offset = Number(query.get("offset") ?? 0);
    const all = [...db.values()]
      .filter((m) => !status || m.status === status)
      .sort((a, b) => (a.meeting_date < b.meeting_date ? 1 : a.meeting_date > b.meeting_date ? -1 : 0));
    return { items: all.slice(offset, offset + limit).map(toListItem), total: all.length };
  });

  registerMock("GET", "/api/meetings/:id", ({ params }) => need(params.id));

  registerMock("POST", "/api/meetings", ({ body }) => {
    const fd = body instanceof FormData ? body : new FormData();
    const text = String(fd.get("transcript_text") ?? "");
    if (!text.trim() && !fd.get("transcript_file") && !fd.get("file")) {
      throw new MockError(422, "VALIDATION_ERROR", "請在音檔、逐字稿檔案、貼上逐字稿三者中擇一提供");
    }
    const id = `mock-${++seq}`;
    const transcript = text.trim() ? parsePasted(text) : doneMeeting.transcript;
    const summarize = String(fd.get("summarize") ?? "true") !== "false";
    const m: Meeting = {
      ...structuredClone(doneMeeting),
      id,
      title: String(fd.get("title") || `逐字稿 ${fd.get("meeting_date") ?? ""}`).trim(),
      meeting_date: String(fd.get("meeting_date") || doneMeeting.meeting_date),
      participants: String(fd.get("participants") ?? "").split(/[,，]/).map((s) => s.trim()).filter(Boolean),
      input_type: text.trim() || fd.get("transcript_file") ? "transcript" : "audio",
      template: String(fd.get("template") || "general"),
      transcript,
      status: summarize ? "done" : "transcribed",
      want_summary: summarize,
      ...(summarize ? {} : { summary: null, action_items: null, decisions: null }),
    };
    db.set(id, m);
    return [201, { id, status: "queued" }];
  });

  registerMock("PATCH", "/api/meetings/:id", ({ params, body }) => {
    const m = need(params.id);
    idle(m, "修改");
    const b = (body ?? {}) as Partial<{ title: string; meeting_date: string; participants: string | string[] }>;
    if (b.title !== undefined) {
      if (!b.title.trim()) throw new MockError(422, "VALIDATION_ERROR", "標題不可空白");
      m.title = b.title.trim();
    }
    if (b.meeting_date) m.meeting_date = b.meeting_date;
    if (b.participants !== undefined) {
      m.participants = (Array.isArray(b.participants) ? b.participants : b.participants.split(/[,，]/))
        .map((s) => s.trim()).filter(Boolean);
    }
    return { id: m.id, status: m.status };
  });

  registerMock("DELETE", "/api/meetings/:id", ({ params }) => {
    idle(need(params.id), "刪除");
    db.delete(params.id);
    return new Response(null, { status: 204 });
  });

  registerMock("DELETE", "/api/meetings/:id/audio", ({ params }) => {
    const m = need(params.id);
    idle(m, "刪除音檔");
    m.audio_available = false;
    return { id: m.id, audio_available: false };
  });

  registerMock("POST", "/api/meetings/:id/retry", ({ params }) => {
    const m = need(params.id);
    if (m.status !== "failed") throw new MockError(409, "INVALID_STATE", "只有失敗的會議可以重試");
    Object.assign(m, structuredClone({
      status: "done", failed_stage: null, error_message: null,
      summary: doneMeeting.summary, action_items: doneMeeting.action_items, decisions: doneMeeting.decisions,
    }));
    return [202, { id: m.id, status: "queued" }];
  });

  registerMock("POST", "/api/meetings/:id/summarize", ({ params }) => {
    const m = need(params.id);
    if (m.status !== "transcribed") throw new MockError(409, "INVALID_STATE", "只有已完成逐字稿、尚未產生摘要的會議可以產生摘要");
    Object.assign(m, structuredClone({
      status: "done", want_summary: true,
      summary: doneMeeting.summary, action_items: doneMeeting.action_items, decisions: doneMeeting.decisions,
    }));
    return [202, { id: m.id, status: "summarizing" }];
  });

  registerMock("PATCH", "/api/meetings/:id/action-items/:item", ({ params, body }) => {
    const m = need(params.id);
    if (m.status !== "done") throw new MockError(409, "INVALID_STATE", "會議尚未完成");
    const item = (m.action_items ?? []).find((a: ActionItem) => a.id === Number(params.item));
    if (!item) throw new MockError(404, "NOT_FOUND", "找不到這個待辦");
    item.is_done = Boolean((body as { is_done?: boolean })?.is_done);
    return item;
  });

  // 檔案下載：只有用 fetch 呼叫時（測試、模組程式）才會走到這裡。畫面上的「匯出 Markdown」「下載 .txt」
  // 是 <a href download>，由瀏覽器直接請求、不經過 window.fetch，所以 Mock 模式（沒有後端）點下去會失敗。
  registerMock("GET", "/api/meetings/:id/export.md", ({ params }) => {
    const m = need(params.id);
    if (m.status !== "done") throw new MockError(409, "INVALID_STATE", "會議尚未完成，無法匯出");
    return new Response(`# ${m.title}\n\n（Mock 模式的匯出內容）\n`, { headers: { "Content-Type": "text/markdown; charset=utf-8" } });
  });
  for (const ext of ["txt", "srt"]) {
    registerMock("GET", `/api/meetings/:id/transcript.${ext}`, ({ params }) => {
      const m = need(params.id);
      return new Response(m.transcript.map((s) => s.text).join("\n"), { headers: { "Content-Type": "text/plain; charset=utf-8" } });
    });
  }
}
