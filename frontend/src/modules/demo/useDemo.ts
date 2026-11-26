import { useEffect, useState } from "react";
import { getDemoStatus } from "./api";

/**
 * DEMO_MODE 是否開啟。整個頁面只問一次（列表空狀態與新增頁都會用到）；問失敗（後端較舊、沒有這個端點、
 * 斷線）視為沒開——寧可不顯示按鈕，也不要出現按了會失敗的按鈕。失敗不快取，下次顯示時會再問一次。
 */
let pending: Promise<boolean> | null = null;

export function fetchDemoEnabled(): Promise<boolean> {
  if (!pending) {
    pending = getDemoStatus().then(
      (r) => r.enabled === true,
      () => {
        pending = null;
        return false;
      },
    );
  }
  return pending;
}

/** 測試用：清掉快取。 */
export function _resetDemoStatus(): void {
  pending = null;
}

export function useDemoEnabled(): boolean {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    let alive = true;
    void fetchDemoEnabled().then((v) => {
      if (alive) setEnabled(v);
    });
    return () => {
      alive = false;
    };
  }, []);
  return enabled;
}
