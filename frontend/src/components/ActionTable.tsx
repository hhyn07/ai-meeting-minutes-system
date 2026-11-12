import type { ActionItem } from "../api";
import { fmtTs } from "../format";

export default function ActionTable({ items }: { items: ActionItem[] }) {
  if (items.length === 0) return <p className="text-slate-500">未擷取到</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b bg-slate-50 text-slate-600">
          <tr>
            <th className="px-3 py-2 font-medium">負責人</th>
            <th className="px-3 py-2 font-medium">事項</th>
            <th className="px-3 py-2 font-medium">期限</th>
            <th className="px-3 py-2 font-medium">來源時間</th>
          </tr>
        </thead>
        <tbody>
          {items.map((a, i) => (
            <tr key={i} className="border-b last:border-0">
              <td className="whitespace-nowrap px-3 py-2">{a.owner}</td>
              <td className="px-3 py-2">{a.task}</td>
              <td className="whitespace-nowrap px-3 py-2">{a.due || "-"}</td>
              <td className="whitespace-nowrap px-3 py-2 font-mono text-slate-500">{fmtTs(a.source_sec)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
