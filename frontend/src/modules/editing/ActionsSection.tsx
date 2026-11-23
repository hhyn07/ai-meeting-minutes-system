/**
 * 待辦事項（actions，priority 10 覆蓋基線）：勾選完成、就地編輯、新增、刪除、確認新項目。
 * 鎖定規則（K4）以 rules.planUpdate 計算（與後端相同）：改內容 → 鎖定；只勾選或只確認 → 不鎖定；任何變更清除「新」。
 * 每列有 result.item.extraFields 插入點（M13b 的日期選擇器用；暫時沒有內容）。
 */
import { useState } from "react";
import type { ActionItem } from "../../api/types";
import { SourceButton } from "../../components/ActionTable";
import Slot from "../../components/Slot";
import { useResult } from "../../result/ResultContext";
import Section from "../../result/Section";
import ActionForm from "./ActionForm";
import { createAction, deleteAction, patchAction, type ActionFields, type ActionPatch } from "./api";
import { btn, btnDanger, DisabledNote, ErrorAlert, LockBadge, ManualLabel, NewBadge, btnPrimary } from "./Badges";
import { isLocked, isManual, planUpdate } from "./rules";
import { indexOfItem, insertItem, patchItem, removeItem, replaceItem } from "./state";
import { nextTempId, useEditor } from "./useEditor";

export default function ActionsEditable() {
  const ed = useEditor();
  const { jumpTo } = useResult();
  const m = ed.meeting;
  const items = m.action_items ?? [];
  const [editingId, setEditingId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);

  const keyOf = (id: number) => `a:${id}`;

  /** 改一項：樂觀更新用 planUpdate 的結果；沒有實際差異就不送請求。 */
  const update = async (item: ActionItem, changes: ActionPatch): Promise<boolean> => {
    const plan = planUpdate("action", item, changes as Record<string, unknown>);
    if (!plan) return true;
    return ed.commit({
      key: keyOf(item.id),
      optimistic: (cur) => patchItem(cur, "action", item.id, plan),
      rollback: (cur) => replaceItem(cur, "action", item.id, item),
      send: () => patchAction(m.id, item.id, changes),
      apply: (cur, r) => replaceItem(cur, "action", item.id, r),
    });
  };

  const save = async (item: ActionItem, f: ActionFields): Promise<boolean> => {
    const changes: ActionPatch = {};
    if (f.task !== item.task) changes.task = f.task;
    if (f.owner !== item.owner) changes.owner = f.owner;
    if (f.due !== (item.due ?? null)) changes.due = f.due;
    const ok = await update(item, changes);
    if (ok) setEditingId(null);
    return ok;
  };

  const create = async (f: ActionFields): Promise<boolean> => {
    const temp: ActionItem = {
      id: nextTempId(), owner: f.owner, task: f.task, due: f.due, is_done: false, source_idx: null, source_sec: null,
      due_date: null, edited_by_user: false, is_new: false, origin: "manual",
    };
    const ok = await ed.commit({
      key: keyOf(temp.id),
      optimistic: (cur) => insertItem(cur, "action", temp),
      rollback: (cur) => removeItem(cur, "action", temp.id),
      send: () => createAction(m.id, f),
      apply: (cur, r) => replaceItem(cur, "action", temp.id, r),
    });
    if (ok) setAdding(false);
    return ok;
  };

  const remove = (item: ActionItem) => {
    if (!window.confirm(`確定要刪除這項待辦嗎？\n「${item.task}」`)) return;
    const index = indexOfItem(m, "action", item.id);
    void ed.commit({
      key: keyOf(item.id),
      optimistic: (cur) => removeItem(cur, "action", item.id),
      rollback: (cur) => insertItem(cur, "action", item, index),
      send: () => deleteAction(m.id, item.id),
    });
  };

  return (
    <Section title="待辦事項">
      <DisabledNote reason={ed.reason} />
      <ErrorAlert message={ed.error} />
      {items.length === 0 && !adding && <p className="text-slate-500">未擷取到</p>}
      {items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <thead className="border-b bg-slate-50 text-slate-600">
              <tr>
                <th className="px-3 py-2 font-medium"><span className="sr-only">完成</span></th>
                <th className="px-3 py-2 font-medium">負責人</th>
                <th className="px-3 py-2 font-medium">事項</th>
                <th className="px-3 py-2 font-medium">期限</th>
                <th className="px-3 py-2 font-medium">{m.has_timestamps ? "來源時間" : "來源句"}</th>
                <th className="px-3 py-2 font-medium"><span className="sr-only">操作</span></th>
              </tr>
            </thead>
            <tbody>
              {items.map((a) => {
                const off = ed.disabled || ed.isPending(keyOf(a.id));
                if (editingId === a.id) {
                  return (
                    <tr key={a.id} className="border-b bg-slate-50 last:border-0">
                      <td colSpan={6} className="px-3 py-2">
                        {/* sticky：表格較寬時（手機）表單固定在可視範圍內，不用橫向捲動才按得到儲存 */}
                        <div className="sticky left-0 max-w-[calc(100vw-5rem)]">
                          <ActionForm initial={a} submitLabel="儲存" onSubmit={(f) => save(a, f)} onCancel={() => setEditingId(null)} />
                        </div>
                      </td>
                    </tr>
                  );
                }
                return (
                  <tr key={a.id} className="border-b last:border-0" data-testid={`action-${a.id}`}>
                    <td className="px-3 py-2">
                      <input type="checkbox" checked={a.is_done} aria-label={`標記完成：${a.task}`} disabled={off}
                        onChange={(e) => void update(a, { is_done: e.target.checked })} className="h-4 w-4" />
                    </td>
                    <td className="whitespace-nowrap px-3 py-2">{a.owner}</td>
                    <td className={`px-3 py-2 ${a.is_done ? "text-slate-400 line-through" : ""}`}>
                      {a.task}
                      {isLocked(a) && <LockBadge />}
                      {a.is_new && <NewBadge />}
                      {a.id > 0 && <Slot name="result.item.extraFields" props={{ meeting: m, item: a, kind: "action" }} />}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2">{a.due || "-"}</td>
                    <td className="whitespace-nowrap px-3 py-2">
                      {isManual(a) ? <ManualLabel /> : <SourceButton src={a} hasTimestamps={m.has_timestamps} onJump={jumpTo} />}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2">
                      <span className="flex gap-1">
                        <button type="button" className={btn} disabled={off} aria-label={`編輯待辦：${a.task}`}
                          title={ed.disabled ? ed.reason ?? undefined : undefined} onClick={() => setEditingId(a.id)}>編輯</button>
                        {a.is_new && (
                          <button type="button" className={btnPrimary} disabled={off} aria-label={`確認新待辦：${a.task}`}
                            onClick={() => void update(a, { is_new: false })}>確認</button>
                        )}
                        <button type="button" className={btnDanger} disabled={off} aria-label={`刪除待辦：${a.task}`}
                          onClick={() => remove(a)}>刪除</button>
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {adding ? (
        <div className="mt-3 rounded-md border bg-slate-50 p-3">
          <ActionForm initial={{ owner: "", task: "", due: null }} submitLabel="新增" onSubmit={create} onCancel={() => setAdding(false)} />
        </div>
      ) : (
        <button type="button" className={`${btn} mt-3`} disabled={ed.disabled} title={ed.disabled ? ed.reason ?? undefined : undefined}
          onClick={() => setAdding(true)}>新增待辦</button>
      )}
    </Section>
  );
}
