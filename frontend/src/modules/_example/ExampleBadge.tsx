import type { MeetingListItem } from "../../api/types";

/** list.rowBadges：列表每一列的小徽章（props 是該列的會議）。 */
export default function ExampleBadge({ meeting }: { meeting: MeetingListItem }) {
  return <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800" title={meeting.id}>範例徽章</span>;
}
