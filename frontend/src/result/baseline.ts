/**
 * 結果頁的基線槽位登記（K8）。由 src/baseline.ts 呼叫。order 間隔 100，讓模組可以插在中間；
 * 要換掉某個基線區塊，用相同 id、較高 priority 登記（例：M04 的可編輯待辦用 id "actions"）。
 *
 * | 槽位 | id（order） |
 * |---|---|
 * | result.summary.sections | overview（100）、keyPoints（200）、actions（300）、decisions（400）；M02 的 openQuestions 用 250 |
 * | result.banner | fakeLlm（50，FAKE_LLM 開啟時）、status（100，處理中或失敗時） |
 * | result.headerActions | edit（100）、delete（200）（readOnly 時整個槽位不顯示） |
 * | result.exportMenu | markdown（100） |
 * | result.transcript.row | row（100，覆蓋型：M08 以較高 priority 換成可編輯列） |
 * | result.jumpHandlers | transcript（100，切到逐字稿並標亮） |
 * | result.topbar、result.transcript.toolbar、result.item.extraFields | （基線沒有內容） |
 */
import { isProcessing } from "../components/StatusBadge";
import {
  registerSlot, type ComponentSlot, type JumpHandlerItem, type MeetingProps, type SlotMap,
} from "../slots";
import {
  ActionsSection, DecisionsSection, DeleteButton, EditButton, FakeLlmBanner, KeyPointsSection, MarkdownExport,
  OverviewSection, StatusBanner, TranscriptRow, jumpToTranscript,
} from "./blocks";

type Item = ComponentSlot<MeetingProps>;

// 物件只建立一次：registerResultBaseline() 重複呼叫時登記的是同一個物件（冪等）
const SECTIONS: Item[] = [
  { id: "overview", order: 100, component: OverviewSection },
  { id: "keyPoints", order: 200, component: KeyPointsSection },
  { id: "actions", order: 300, component: ActionsSection },
  { id: "decisions", order: 400, component: DecisionsSection },
];
const BANNERS: Item[] = [
  { id: "fakeLlm", order: 50, component: FakeLlmBanner },     // 元件自己依 /api/health 決定要不要顯示
  { id: "status", order: 100, component: StatusBanner,
    when: ({ meeting }) => isProcessing(meeting.status) || meeting.status === "failed" },
];
const HEADER_ACTIONS: Item[] = [
  { id: "edit", order: 100, component: EditButton },
  { id: "delete", order: 200, component: DeleteButton },
];
const EXPORT_MENU: Item[] = [{ id: "markdown", order: 100, component: MarkdownExport }];
const ROW: SlotMap["result.transcript.row"] = { id: "row", order: 100, component: TranscriptRow };
const JUMP: JumpHandlerItem = { id: "transcript", order: 100, handle: jumpToTranscript };

export function registerResultBaseline(): void {
  SECTIONS.forEach((it) => registerSlot("result.summary.sections", it));
  BANNERS.forEach((it) => registerSlot("result.banner", it));
  HEADER_ACTIONS.forEach((it) => registerSlot("result.headerActions", it));
  EXPORT_MENU.forEach((it) => registerSlot("result.exportMenu", it));
  registerSlot("result.transcript.row", ROW);
  registerSlot("result.jumpHandlers", JUMP);
}
