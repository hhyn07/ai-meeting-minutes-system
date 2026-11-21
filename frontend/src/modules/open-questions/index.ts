/**
 * M02 待確認事項與重點來源（前端部分）：在 result.summary.sections 新增 openQuestions 區塊（order 250，
 * 介於重點 200 與待辦 300 之間；為空時不顯示）。重點的來源標籤已由 S0-B 的 keyPoints 區塊呈現，不需另改。
 */
import { registerSlot } from "../../slots";
import OpenQuestionsSection, { hasOpenQuestions } from "./OpenQuestionsSection";

registerSlot("result.summary.sections", {
  id: "openQuestions",
  order: 250,
  component: OpenQuestionsSection,
  when: ({ meeting }) => hasOpenQuestions(meeting),
});
