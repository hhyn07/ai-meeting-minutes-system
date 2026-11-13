import type { Segment } from "./api";

/** 秒數 → mm:ss（超過 60 分鐘時分鐘數繼續累加） */
export function fmtTs(sec: number | null | undefined): string {
  const total = Math.max(0, Math.floor(sec ?? 0));
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function todayISO(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function stemOf(filename: string): string {
  const i = filename.lastIndexOf(".");
  return i > 0 ? filename.slice(0, i) : filename;
}

/** 來源標籤：有時間戳記顯示 mm:ss；沒有則顯示句編號（#n，從 1 起算）；無法確認顯示「來源未確認」 */
export function sourceLabel(
  src: { source_idx: number | null; source_sec: number | null },
  hasTimestamps: boolean,
): string {
  if (hasTimestamps) return src.source_sec === null ? "來源未確認" : fmtTs(src.source_sec);
  return src.source_idx === null ? "來源未確認" : `#${src.source_idx + 1}`;
}

/** 逐字稿純文字（與後端 transcript.txt 同格式），供「複製全文」使用 */
export function transcriptText(segments: Segment[], hasTimestamps: boolean, withTime: boolean): string {
  return segments
    .map((s) => {
      const prefix = withTime ? (hasTimestamps ? `[${fmtTs(s.start_sec)}] ` : `[#${s.idx + 1}] `) : "";
      return `${prefix}${s.speaker ? `${s.speaker}：` : ""}${s.text}`;
    })
    .join("\n");
}

/** 依時間找最接近的句子（P0 舊資料沒有 source_idx 時使用） */
export function nearestIdx(segments: Segment[], sec: number): number | null {
  let best: number | null = null;
  for (const s of segments) if (s.start_sec <= sec) best = s.idx;
  return best ?? (segments[0]?.idx ?? null);
}
