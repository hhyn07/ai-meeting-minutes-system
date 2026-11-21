/** M01 前端：橫幅只在比例 > 50% 且會議完成時出現（規格書 §5.3 驗收 3）。 */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import Slot from "../../components/Slot";
import { doneMeeting } from "../../mock/fixtures";
import { _restoreSlots, _snapshotSlots } from "../../slots";
import { UNVERIFIED_BANNER_RATIO, showUnverifiedBanner } from "./Banner";
// 模組入口只會執行一次（匯入有快取），所以在檔案載入時就登記；
// 不要放在 beforeEach：afterEach 還原槽位後，快取的匯入不會再登記一次。
import "./index";

let saved: ReturnType<typeof _snapshotSlots>;
beforeEach(() => {
  saved = _snapshotSlots();
});
afterEach(() => {
  _restoreSlots(saved);
  cleanup();
});

const withRatio = (unverified_ratio: number | null | undefined, status: "done" | "summarizing" = "done") =>
  ({ ...doneMeeting, status, unverified_ratio });

describe("showUnverifiedBanner", () => {
  it("門檻是 0.5，且「大於」才顯示", () => {
    expect(UNVERIFIED_BANNER_RATIO).toBe(0.5);
    expect(showUnverifiedBanner(withRatio(0.51))).toBe(true);
    expect(showUnverifiedBanner(withRatio(0.5))).toBe(false);
    expect(showUnverifiedBanner(withRatio(0))).toBe(false);
    expect(showUnverifiedBanner(withRatio(1))).toBe(true);
  });

  it("沒有欄位、null、或會議未完成時不顯示", () => {
    expect(showUnverifiedBanner(withRatio(undefined))).toBe(false);
    expect(showUnverifiedBanner(withRatio(null))).toBe(false);
    expect(showUnverifiedBanner(withRatio(0.9, "summarizing"))).toBe(false);
  });
});

describe("result.banner 槽位（經由模組入口登記）", () => {
  it("比例 > 50% 時顯示提醒文字與百分比", () => {
    render(<Slot name="result.banner" props={{ meeting: withRatio(0.75) }} />);
    const note = screen.getByRole("note");
    expect(note.textContent).toContain("多數項目的來源未能確認，請人工核對");
    expect(note.textContent).toContain("75%");
  });

  it("比例剛好 50%、沒有欄位、或處理中時不渲染", () => {
    for (const m of [withRatio(0.5), withRatio(undefined), withRatio(0.9, "summarizing")]) {
      const { container, unmount } = render(<Slot name="result.banner" props={{ meeting: m }} />);
      expect(container.querySelector("[data-testid='unverified-banner']")).toBeNull();
      unmount();
    }
  });
});
