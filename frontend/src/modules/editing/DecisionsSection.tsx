/** 決議事項（decisions，priority 10 覆蓋基線）：就地編輯、新增、刪除、確認新項目。規則同待辦（沒有 is_done）。 */
import type { Decision } from "../../api/types";
import { SourceButton } from "../../components/ActionTable";
import Slot from "../../components/Slot";
import { useResult } from "../../result/ResultContext";
import Section from "../../result/Section";
import AddText from "./AddText";
import { createDecision, deleteDecision, patchDecision } from "./api";
import { IconTrash } from "../../components/icons";
import { btnPrimary, DisabledNote, ErrorAlert, iconDelete, LockBadge, ManualLabel, NewBadge } from "./Badges";
import EditableText from "./EditableText";
import { checkContent, isLocked, isManual, planUpdate } from "./rules";
import { indexOfItem, insertItem, patchItem, removeItem, replaceItem } from "./state";
import { nextTempId, useEditor } from "./useEditor";

export default function DecisionsEditable() {
  const ed = useEditor();
  const { jumpTo } = useResult();
  const m = ed.meeting;
  const items = m.decisions ?? [];
  const keyOf = (id: number) => `d:${id}`;

  const update = async (item: Decision, changes: { content?: string; is_new?: false }): Promise<boolean> => {
    const plan = planUpdate("decision", item, changes);
    if (!plan) return true;
    return ed.commit({
      key: keyOf(item.id),
      optimistic: (cur) => patchItem(cur, "decision", item.id, plan),
      rollback: (cur) => replaceItem(cur, "decision", item.id, item),
      send: () => patchDecision(m.id, item.id, changes),
      apply: (cur, r) => replaceItem(cur, "decision", item.id, r),
    });
  };

  const create = (content: string) => {
    const temp: Decision = { id: nextTempId(), content, source_idx: null, source_sec: null, edited_by_user: false, is_new: false, origin: "manual" };
    return ed.commit({
      key: keyOf(temp.id),
      optimistic: (cur) => insertItem(cur, "decision", temp),
      rollback: (cur) => removeItem(cur, "decision", temp.id),
      send: () => createDecision(m.id, { content }),
      apply: (cur, r) => replaceItem(cur, "decision", temp.id, r),
    });
  };

  const remove = (item: Decision) => {
    if (!window.confirm(`確定要刪除這項決議嗎？\n「${item.content}」`)) return;
    const index = indexOfItem(m, "decision", item.id);
    void ed.commit({
      key: keyOf(item.id),
      optimistic: (cur) => removeItem(cur, "decision", item.id),
      rollback: (cur) => insertItem(cur, "decision", item, index),
      send: () => deleteDecision(m.id, item.id),
    });
  };

  return (
    <Section title="決議事項">
      <DisabledNote reason={ed.reason} />
      <ErrorAlert message={ed.error} />
      {items.length > 0 ? (
        <ul className="max-w-[42rem] space-y-3">
          {items.map((d) => {
            const off = ed.disabled || ed.isPending(keyOf(d.id));
            return (
              <li key={d.id} data-testid={`decision-${d.id}`} className="group flex items-start gap-3 border-l-2 border-steel-300 pl-4">
                <div className="min-w-0 flex-1 text-[15px] leading-7">
                  <EditableText value={d.content} label={`決議：${d.content}`} check={checkContent}
                    onSave={(v) => update(d, { content: v })} disabled={off} disabledReason={ed.reason}>
                    {d.content}
                    {isLocked(d) && <LockBadge />}
                    {d.is_new && <NewBadge />}
                    {"　"}
                    {isManual(d) ? <ManualLabel /> : <SourceButton src={d} hasTimestamps={m.has_timestamps} onJump={jumpTo} />}
                  </EditableText>
                  {d.is_new && (
                    <>{" "}<button type="button" className={`${btnPrimary} ml-1`} disabled={off} aria-label={`確認新決議：${d.content}`}
                      onClick={() => void update(d, { is_new: false })}>確認</button></>
                  )}
                  {d.id > 0 && <Slot name="result.item.extraFields" props={{ meeting: m, item: d, kind: "decision" }} />}
                </div>
                <button type="button" className={iconDelete} disabled={off} aria-label={`刪除決議：${d.content}`} title="刪除"
                  onClick={() => remove(d)}><IconTrash className="h-4 w-4" /></button>
              </li>
            );
          })}
        </ul>
      ) : <p className="text-ink-soft">未擷取到</p>}
      <AddText noun="決議" check={checkContent} onAdd={create} disabled={ed.disabled} disabledReason={ed.reason} />
    </Section>
  );
}
