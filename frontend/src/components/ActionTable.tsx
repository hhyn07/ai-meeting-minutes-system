import type { ActionItem, SourceRef } from "../api";
import { sourceLabel } from "../format";

interface Props {
  items: ActionItem[];
  hasTimestamps: boolean;
  /** 唯讀（K8 readOnly）：勾選框停用 */
  readOnly?: boolean;
  onToggle: (item: ActionItem, done: boolean) => void;
  onJump: (src: SourceRef) => void;
}

export default function ActionTable({ items, hasTimestamps, readOnly = false, onToggle, onJump }: Props) {
  if (items.length === 0) return <p className="text-slate-500">未擷取到</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b bg-slate-50 text-slate-600">
          <tr>
            <th className="px-3 py-2 font-medium"><span className="sr-only">完成</span></th>
            <th className="px-3 py-2 font-medium">負責人</th>
            <th className="px-3 py-2 font-medium">事項</th>
            <th className="px-3 py-2 font-medium">期限</th>
            <th className="px-3 py-2 font-medium">{hasTimestamps ? "來源時間" : "來源句"}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((a) => (
            <tr key={a.id} className="border-b last:border-0">
              <td className="px-3 py-2">
                <input type="checkbox" checked={a.is_done} aria-label={`標記完成：${a.task}`} disabled={readOnly}
                  onChange={(e) => onToggle(a, e.target.checked)} className="h-4 w-4" />
              </td>
              <td className="whitespace-nowrap px-3 py-2">{a.owner}</td>
              <td className={`px-3 py-2 ${a.is_done ? "text-slate-400 line-through" : ""}`}>{a.task}</td>
              <td className="whitespace-nowrap px-3 py-2">{a.due || "-"}</td>
              <td className="whitespace-nowrap px-3 py-2">
                <SourceButton src={a} hasTimestamps={hasTimestamps} onJump={onJump} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SourceButton({ src, hasTimestamps, onJump }: {
  src: { source_idx: number | null; source_sec: number | null };
  hasTimestamps: boolean;
  onJump: (src: { source_idx: number | null; source_sec: number | null }) => void;
}) {
  const label = sourceLabel(src, hasTimestamps);
  if (src.source_idx === null && src.source_sec === null) {
    return <span className="text-xs text-amber-700">{label}</span>;
  }
  return (
    <button type="button" onClick={() => onJump(src)} title="跳到逐字稿的這一句"
      className="font-mono text-slate-600 underline decoration-dotted hover:text-indigo-700">
      {label}
    </button>
  );
}
