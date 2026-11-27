/** 概要（result.summary.sections 的 overview，priority 10 覆蓋基線）：可就地編輯；改過即鎖定（K4）。 */
import { patchSummary as apiPatchSummary } from "./api";
import { DisabledNote, ErrorAlert, LockBadge } from "./Badges";
import EditableText from "./EditableText";
import { checkOverview } from "./rules";
import Section from "../../result/Section";
import { patchSummary } from "./state";
import { useEditor } from "./useEditor";

export default function OverviewEditable() {
  const ed = useEditor();
  const m = ed.meeting;
  const s = m.summary;
  if (!s) return <Section title="摘要"><p className="text-ink-soft">未擷取到</p></Section>;

  const save = (value: string) => ed.commit({
    key: "overview",
    optimistic: (cur) => patchSummary(cur, { overview: value, edited_by_user: true }),
    rollback: (cur) => patchSummary(cur, { overview: s.overview, edited_by_user: s.edited_by_user }),
    send: () => apiPatchSummary(m.id, { overview: value }),
    // 只採用這次改的欄位：避免蓋掉同時進行中的重點編輯
    apply: (cur, r) => patchSummary(cur, { overview: r.overview, edited_by_user: r.edited_by_user }),
  });

  return (
    <Section title="摘要">
      <DisabledNote reason={ed.reason} />
      <ErrorAlert message={ed.error} />
      <div className="group max-w-[42rem] whitespace-pre-wrap text-[15.5px] leading-[1.9]" data-testid="overview">
        <EditableText value={s.overview} label="概要" check={checkOverview} onSave={save} multiline
          disabled={ed.disabled || ed.isPending("overview")} disabledReason={ed.reason} />
        {s.edited_by_user && <LockBadge />}
      </div>
    </Section>
  );
}
