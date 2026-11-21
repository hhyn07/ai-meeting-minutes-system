import type { Meeting } from "../../api/types";

declare module "../../api/types" {
  interface Meeting {
    /** M01：待辦＋決議中「來源未確認」的比例（0～1）；沒有項目或會議未完成時沒有這個欄位或為 null */
    unverified_ratio?: number | null;
  }
}

/** 與後端 services/validators.py 的 UNVERIFIED_BANNER_RATIO 相同：比例「大於」此值才提示（剛好 50% 不提示）。 */
export const UNVERIFIED_BANNER_RATIO = 0.5;

/** result.banner 的 when：只有已完成的會議、且比例大於門檻時才顯示。 */
export function showUnverifiedBanner(meeting: Pick<Meeting, "status" | "unverified_ratio">): boolean {
  const r = meeting.unverified_ratio;
  return meeting.status === "done" && typeof r === "number" && r > UNVERIFIED_BANNER_RATIO;
}

/** M01：多數待辦與決議找不到逐字稿來源時的提醒。純文字渲染；不依賴顏色傳達（有文字與圖示）。 */
export default function UnverifiedBanner({ meeting }: { meeting: Meeting }) {
  const pct = Math.round((meeting.unverified_ratio ?? 0) * 100);
  return (
    <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900" role="note"
      data-testid="unverified-banner">
      <p className="font-medium">⚠ 多數項目的來源未能確認，請人工核對</p>
      <p className="mt-1 text-xs">
        待辦與決議中約 {pct}% 找不到對應的逐字稿原句（標示為「來源未確認」），內容可能不準確；請對照逐字稿檢查。
      </p>
    </div>
  );
}
