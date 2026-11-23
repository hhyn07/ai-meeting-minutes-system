/**
 * M04 人工編輯（前端部分）。只登記，不修改任何共用檔。
 *
 * | 槽位 | id（order／priority） | 說明 |
 * |---|---|---|
 * | result.summary.sections | overview（100，priority 10） | 概要可就地編輯；改過即鎖定 |
 * | result.summary.sections | keyPoints（200，priority 10） | 重點編輯、新增、刪除（整份取代，1 到 7 項） |
 * | result.summary.sections | actions（300，priority 10） | 待辦：勾選、編輯、新增、刪除、確認新項目；每列有 result.item.extraFields 插入點 |
 * | result.summary.sections | decisions（400，priority 10） | 決議：編輯、新增、刪除、確認新項目 |
 *
 * 覆蓋的是基線的同 id 區塊；只在會議 done 時覆蓋（其他狀態退回基線的唯讀版）。
 * readOnly（K8）或處理中時，元件自己停用所有編輯並顯示原因。
 * 移除這個資料夾後，系統回到唯讀的基線畫面（但後端的編輯端點仍在）。
 */
import { registerSlot } from "../../slots";
import ActionsEditable from "./ActionsSection";
import DecisionsEditable from "./DecisionsSection";
import KeyPointsEditable from "./KeyPointsSection";
import OverviewEditable from "./OverviewSection";

const done = ({ meeting }: { meeting: { status: string } }) => meeting.status === "done";

registerSlot("result.summary.sections", { id: "overview", order: 100, priority: 10, component: OverviewEditable, when: done });
registerSlot("result.summary.sections", { id: "keyPoints", order: 200, priority: 10, component: KeyPointsEditable, when: done });
registerSlot("result.summary.sections", { id: "actions", order: 300, priority: 10, component: ActionsEditable, when: done });
registerSlot("result.summary.sections", { id: "decisions", order: 400, priority: 10, component: DecisionsEditable, when: done });
