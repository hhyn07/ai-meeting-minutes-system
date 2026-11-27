/**
 * 重點（keyPoints，priority 10 覆蓋基線）：就地編輯、新增、刪除。PATCH /summary 的 key_points 是「整份取代」（1 到 7 項），
 * 所以每次操作都以目前畫面上的整份清單送出（只送 text 與 source_idx，source_sec 由伺服器依句子回填，K5）。
 * 重點沒有逐項的鎖定欄位，鎖定標記在整份摘要（summary.edited_by_user）。
 */
import { patchSummary as apiPatchSummary } from "./api";
import AddText from "./AddText";
import { IconTrash } from "../../components/icons";
import { DisabledNote, ErrorAlert, iconDelete, LockBadge } from "./Badges";
import EditableText from "./EditableText";
import { checkKeyPoint, LIMITS } from "./rules";
import { SourceButton } from "../../components/ActionTable";
import { useResult } from "../../result/ResultContext";
import Section from "../../result/Section";
import { normalizePoints, patchSummary, pointsPayload } from "./state";
import type { TextItem } from "../../api/types";
import { useEditor } from "./useEditor";

export default function KeyPointsEditable() {
  const ed = useEditor();
  const { jumpTo } = useResult();
  const m = ed.meeting;
  const points = normalizePoints(m.summary);
  const prevEdited = m.summary?.edited_by_user;
  const busy = ed.disabled || ed.isPending("keyPoints") || !m.summary;

  /** 以整份新清單取代；失敗時還原成操作前的清單。 */
  const replace = (next: TextItem[]) => ed.commit({
    key: "keyPoints",
    optimistic: (cur) => patchSummary(cur, { key_points: next, edited_by_user: true }),
    rollback: (cur) => patchSummary(cur, { key_points: points, edited_by_user: prevEdited }),
    send: () => apiPatchSummary(m.id, { key_points: pointsPayload(next) }),
    apply: (cur, r) => patchSummary(cur, { key_points: r.key_points, edited_by_user: r.edited_by_user }),
  });

  const edit = (i: number, text: string) => replace(points.map((p, j) => (j === i ? { ...p, text } : p)));
  const add = (text: string) => replace([...points, { text, source_idx: null, source_sec: null }]);
  const remove = (i: number) => {
    if (!window.confirm(`確定要刪除這項重點嗎？\n「${points[i].text}」`)) return;
    void replace(points.filter((_, j) => j !== i));
  };

  const atMin = points.length <= LIMITS.keyPointsMin;
  const atMax = points.length >= LIMITS.keyPointsMax;
  return (
    <Section title="重點">
      <DisabledNote reason={ed.reason} />
      <ErrorAlert message={ed.error} />
      {m.summary?.edited_by_user && <p className="mb-3 text-[13px] text-ink-soft"><LockBadge /> 人工修改，重新產生時會保留</p>}
      {points.length > 0 ? (
        <ul className="max-w-[42rem] space-y-3">
          {points.map((p, i) => (
            // 以位置當 key：重點沒有 id，且整份取代後位置就是身分
            <li key={i} className="group flex items-start gap-3">
              <span aria-hidden="true" className="mt-[11px] h-1.5 w-1.5 shrink-0 rounded-full bg-steel-400" />
              <div className="min-w-0 flex-1 text-[15px] leading-7">
                <EditableText value={p.text} label={`重點 ${i + 1}`} check={checkKeyPoint} onSave={(v) => edit(i, v)}
                  disabled={busy} disabledReason={ed.reason}>
                  {p.text}
                  {p.source_idx !== null && <>{" "}<SourceButton src={p} hasTimestamps={m.has_timestamps} onJump={jumpTo} /></>}
                </EditableText>
              </div>
              <button type="button" className={iconDelete} onClick={() => remove(i)} aria-label={`刪除重點 ${i + 1}`}
                disabled={busy || atMin} title={atMin ? `至少要保留 ${LIMITS.keyPointsMin} 項重點` : "刪除"}><IconTrash className="h-4 w-4" /></button>
            </li>
          ))}
        </ul>
      ) : <p className="text-ink-soft">未擷取到</p>}
      <AddText noun="重點" check={checkKeyPoint} onAdd={add} disabled={busy} disabledReason={ed.reason}
        limitReason={atMax ? `最多 ${LIMITS.keyPointsMax} 項重點` : null} />
    </Section>
  );
}
