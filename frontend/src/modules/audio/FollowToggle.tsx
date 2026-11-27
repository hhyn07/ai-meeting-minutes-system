/**
 * M03 的「跟隨播放位置」開關（槽位 result.transcript.toolbar）與自動捲動。
 *
 * 播放中，目前那一句換掉時把它捲到畫面中央；使用者用滾輪、觸控或鍵盤捲動後 5 秒內不自動捲動，
 * 以免和使用者搶畫面。程式自己捲動（scrollIntoView）不會被當成「使用者捲動」，因為只監聽
 * wheel、touchmove 與捲動用的按鍵，不監聽 scroll 事件。
 */
import { useEffect, useRef, useState } from "react";
import { USER_SCROLL_PAUSE_MS, autoScrollAllowed, useActiveIdx, usePlaying } from "./playback";

const SCROLL_KEYS = new Set(["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "]);

export default function FollowToggle() {
  const active = useActiveIdx();
  const playing = usePlaying();
  const [follow, setFollow] = useState(true);
  const lastUserScroll = useRef(0);

  useEffect(() => {
    const mark = () => { lastUserScroll.current = Date.now(); };
    const onKey = (e: KeyboardEvent) => {
      const el = e.target instanceof Element ? e.target : null;
      if (!SCROLL_KEYS.has(e.key) || el?.closest("input, textarea, select, button, [contenteditable]")) return;
      mark();
    };
    window.addEventListener("wheel", mark, { passive: true });
    window.addEventListener("touchmove", mark, { passive: true });
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("wheel", mark);
      window.removeEventListener("touchmove", mark);
      window.removeEventListener("keydown", onKey);
    };
  }, []);

  useEffect(() => {
    if (!follow || !playing || active === null) return;
    if (!autoScrollAllowed(Date.now(), lastUserScroll.current, USER_SCROLL_PAUSE_MS)) return;
    document.getElementById(`seg-${active}`)?.scrollIntoView?.({ block: "center", behavior: "smooth" });
  }, [active, follow, playing]);

  return (
    <label className="flex items-center gap-2 text-[13px] text-ink-soft">
      <input type="checkbox" className="check" checked={follow} onChange={(e) => setFollow(e.target.checked)} />
      跟隨播放位置
    </label>
  );
}
