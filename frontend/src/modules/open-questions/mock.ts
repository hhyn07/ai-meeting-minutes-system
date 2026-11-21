/**
 * Mock 模式（npm run dev:mock）：讓 done 的假會議帶有待確認事項（形狀符合 K6）。
 * 共用 fixtures 不改（S0-B：模組要加欄位時在自己的 mock.ts 擴充）；做法是包住基線的
 * GET /api/meetings/:id，在回應上補 summary.open_questions。
 *
 * 載入時機：installMock() 會載入本檔（import 有快取，只執行一次），所以邏輯放在可重複呼叫的
 * registerOpenQuestionsMock()，測試可以在 _resetMocks() 之後自己呼叫。
 */
import type { Meeting, TextItem } from "../../api/types";
import { findMock, registerMock } from "../../mock/registry";

/** 與 fixtures 的 demo-done 逐字稿對得上：第 3 句（20 秒）是簡報範本；另一項刻意沒有來源，示範「來源未確認」。 */
export const MOCK_OPEN_QUESTIONS: TextItem[] = [
  { text: "學校範本是否有指定的版本？", source_idx: 3, source_sec: 20 },
  { text: "部署方式要用 Docker 還是直接安裝，尚未決定", source_idx: null, source_sec: null },
];

/** demo-long 保持舊形狀（沒有待確認事項），用來示範「舊會議照常顯示」。 */
const LEGACY_IDS = new Set(["demo-long"]);

function withOpenQuestions(m: Meeting): Meeting {
  if (m.status !== "done" || !m.summary || m.summary.open_questions !== undefined || LEGACY_IDS.has(m.id)) return m;
  return { ...m, summary: { ...m.summary, open_questions: structuredClone(MOCK_OPEN_QUESTIONS) } };
}

export function registerOpenQuestionsMock(): void {
  const base = findMock("GET", "/api/meetings/_")?.handler;   // 基線的處理器；找不到就不覆蓋
  if (!base) return;
  registerMock("GET", "/api/meetings/:id", async (req) => {
    const res = await base(req);
    const isMeeting = typeof res === "object" && res !== null && !(res instanceof Response) && !Array.isArray(res);
    return isMeeting && "status" in res ? withOpenQuestions(res as Meeting) : res;
  });
}

registerOpenQuestionsMock();
