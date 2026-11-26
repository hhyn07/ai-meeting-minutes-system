/** M06 的資料組裝（比照後端 load_demo）：純函式，不需要畫面。 */
import { describe, expect, it } from "vitest";
import { DEMO_RAW } from "./demoData";
import { buildDemoMeeting, demoTitle, isoDate, TITLE_SUFFIX } from "./demoMeeting";

const TODAY = new Date(2026, 10, 25);     // 2026-11-25（本地時間）
const m = buildDemoMeeting(DEMO_RAW, "demo-x", TODAY);

describe("buildDemoMeeting", () => {
  it("符合規格最低要求：done、示範、≥ 40 句且有說話者、各區塊齊全", () => {
    expect(m.status).toBe("done");
    expect(m.is_demo).toBe(true);
    expect(m.transcript.length).toBeGreaterThanOrEqual(40);
    expect(m.transcript.every((s) => Boolean(s.speaker))).toBe(true);
    expect(m.summary?.overview).toBeTruthy();
    expect(m.summary?.key_points.length).toBeGreaterThan(0);
    expect(m.summary?.open_questions?.length).toBeGreaterThan(0);
    expect(m.decisions?.length).toBeGreaterThan(0);
    expect(m.audio_available).toBe(true);
  });

  it("標題加「（示範）」且只加一次；會議日期是今天", () => {
    expect(m.title.endsWith(TITLE_SUFFIX)).toBe(true);
    expect(demoTitle("週會（示範）")).toBe("週會（示範）");
    expect(demoTitle("")).toBe("示範會議（示範）");
    expect(m.meeting_date).toBe("2026-11-25");
  });

  it("來源（K5）：source_sec 由來源句的 start 回填；來源未確認＝兩者皆 null；至少有一條未確認的待辦", () => {
    const starts = new Map(m.transcript.map((s) => [s.idx, s.start_sec]));
    for (const it of [...(m.action_items ?? []), ...(m.decisions ?? []), ...(m.summary?.key_points ?? [])]) {
      const src = it as { source_idx: number | null; source_sec: number | null };
      if (src.source_idx === null) expect(src.source_sec).toBeNull();
      else expect(src.source_sec).toBe(starts.get(src.source_idx));
    }
    expect((m.action_items ?? []).filter((a) => a.source_idx === null)).toHaveLength(1);
  });

  it("待辦：一條有期限（due_in_days → due_date）、一條已完成，其餘旗標為預設", () => {
    const by = new Map((m.action_items ?? []).map((a) => [a.task, a]));
    expect(by.get("填寫並送出學生活動中心大廳的場地申請表")?.due_date).toBe("2026-11-28");
    expect(by.get("完成海報初稿")?.due_date).toBe("2026-12-09");
    expect(by.get("完成海報初稿")?.due).toBe("兩週內");
    expect((m.action_items ?? []).filter((a) => a.is_done)).toHaveLength(1);
    expect((m.action_items ?? []).every((a) => a.origin === "ai" && !a.edited_by_user && !a.is_new)).toBe(true);
    expect(new Set((m.action_items ?? []).map((a) => a.id)).size).toBe(m.action_items?.length);
  });

  it("每次組裝都是獨立的物件（改一場不影響另一場）", () => {
    const a = buildDemoMeeting(DEMO_RAW, "a", TODAY);
    const b = buildDemoMeeting(DEMO_RAW, "b", TODAY);
    a.transcript[0].text = "改過";
    a.action_items![0].task = "改過";
    expect(b.transcript[0].text).toBe(DEMO_RAW.transcript[0].text);
    expect(b.action_items![0].task).toBe(DEMO_RAW.summary.action_items[0].task);
  });
});

describe("isoDate", () => {
  it("跨月、跨年、閏日", () => {
    expect(isoDate(new Date(2026, 11, 30), 3)).toBe("2027-01-02");
    expect(isoDate(new Date(2028, 1, 28), 1)).toBe("2028-02-29");
    expect(isoDate(new Date(2026, 0, 5))).toBe("2026-01-05");
  });
});
