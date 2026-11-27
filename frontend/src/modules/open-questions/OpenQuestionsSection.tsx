/**
 * M02 待確認事項（前端部分）：結果頁「摘要與待辦」分頁新增一個區塊，列出會議中沒有結論、
 * 需要與會者之後確認的事項。後端欄位 summary.open_questions 由 backend/app 的 M02 提供（K6）。
 */
import type { Meeting, TextItem } from "../../api/types";
import { SourceButton } from "../../components/ActionTable";
import { useResult } from "../../result/ResultContext";
import Section from "../../result/Section";

declare module "../../api/types" {
  interface Summary {
    /** M02：待確認事項（K6 物件形狀）；M02 之前的舊會議沒有這個欄位或為空陣列 */
    open_questions?: TextItem[];
  }
}

/** 取出可顯示的待確認事項：欄位缺漏（舊會議、舊後端）、不是陣列、或項目沒有文字時略過。 */
export function openQuestionsOf(meeting: Pick<Meeting, "summary">): TextItem[] {
  const raw = meeting.summary?.open_questions;
  if (!Array.isArray(raw)) return [];
  return raw.filter((q): q is TextItem => Boolean(q) && typeof q.text === "string" && q.text.trim() !== "");
}

/** result.summary.sections 的 when：只有已完成且至少有一項時才顯示（為空時不顯示，§5.4）。 */
export function hasOpenQuestions(meeting: Pick<Meeting, "status" | "summary">): boolean {
  return meeting.status === "done" && openQuestionsOf(meeting).length > 0;
}

/**
 * 來源標籤沿用 K5：有來源可跳轉到逐字稿；來源無法確認時顯示「來源未確認」。
 * 文字一律以純文字渲染（不使用 dangerouslySetInnerHTML），LLM 輸出的內容不會被當成 HTML。
 */
export default function OpenQuestionsSection() {
  const { meeting: m, jumpTo } = useResult();
  const questions = openQuestionsOf(m);
  return (
    <Section title="待確認事項" description="以下事項在逐字稿中沒有結論，需要與會者之後確認。">
      <ul className="max-w-[42rem] space-y-3" data-testid="open-questions">
        {questions.map((q, i) => (
          <li key={i} className="flex gap-3">
            {/* 空心圓＝尚未有結論（重點是實心圓） */}
            <span aria-hidden="true" className="mt-[10px] h-2 w-2 shrink-0 rounded-full border-[1.5px] border-steel-500" />
            <div className="min-w-0 text-[15px] leading-7">
              {q.text}{" "}<SourceButton src={q} hasTimestamps={m.has_timestamps} onJump={jumpTo} />
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}
