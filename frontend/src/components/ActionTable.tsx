import type { ActionItem } from "../api";
import { sourceLabel } from "../format";
import { IconAlert } from "./icons";
import { actionCell, actionRow, actionTable, actionTbody, actionTh, actionThead } from "./tableStyles";

interface Props {
  items: ActionItem[];
  hasTimestamps: boolean;
  /** 唯讀（K8 readOnly）：勾選框停用 */
  readOnly?: boolean;
  onToggle: (item: ActionItem, done: boolean) => void;
  onJump: (src: { source_idx: number | null; source_sec: number | null }) => void;
}

/** 基線（唯讀版）待辦表。M04 的可編輯版共用 tableStyles，兩者外觀一致；窄螢幕每列轉為堆疊版面。 */
export default function ActionTable({ items, hasTimestamps, readOnly = false, onToggle, onJump }: Props) {
  if (items.length === 0) return <p className="text-ink-soft">未擷取到</p>;
  return (
    <table className={actionTable}>
      <thead className={actionThead}>
        <tr>
          <th className={actionTh}><span className="sr-only">完成</span></th>
          <th className={actionTh}>負責人</th>
          <th className={actionTh}>事項</th>
          <th className={actionTh}>期限</th>
          <th className={actionTh}>{hasTimestamps ? "來源時間" : "來源句"}</th>
        </tr>
      </thead>
      <tbody className={actionTbody}>
        {items.map((a) => (
          <tr key={a.id} className={actionRow}>
            <td className={actionCell.check}>
              <input type="checkbox" checked={a.is_done} aria-label={`標記完成：${a.task}`} disabled={readOnly}
                onChange={(e) => onToggle(a, e.target.checked)} className="check" />
            </td>
            <td className={actionCell.owner}>{a.owner}</td>
            <td className={actionCell.task}><span className={a.is_done ? "text-ink-soft line-through decoration-ink-faint" : ""}>{a.task}</span></td>
            <td className={actionCell.due}>{a.due || "—"}</td>
            <td className={actionCell.source}>
              <SourceButton src={a} hasTimestamps={hasTimestamps} onJump={onJump} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/**
 * 來源標籤（K5）：有來源＝可點擊的小標籤，點了切到逐字稿並標亮該句（有音檔時從該句播放）；
 * 來源無法確認＝明確標示「來源未確認」，不是按鈕、不能點。名稱只含時間／句編號（測試以 name: "00:12" 查詢）。
 */
export function SourceButton({ src, hasTimestamps, onJump }: {
  src: { source_idx: number | null; source_sec: number | null };
  hasTimestamps: boolean;
  onJump: (src: { source_idx: number | null; source_sec: number | null }) => void;
}) {
  const label = sourceLabel(src, hasTimestamps);
  if (src.source_idx === null && src.source_sec === null) {
    return (
      <span className="source-flag" title="找不到對應的逐字稿原句，請人工核對">
        <IconAlert className="h-3 w-3 shrink-0" />{label}
      </span>
    );
  }
  return (
    <button type="button" onClick={() => onJump(src)} title="跳到逐字稿的這一句" className="source-chip">
      {label}
    </button>
  );
}
