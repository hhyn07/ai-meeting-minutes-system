/**
 * 結果頁共用狀態（契約 K8 的 ResultContext）。結果頁的槽位元件用 useResult() 取得，不必透過 props 一層層傳。
 *
 * | 欄位 | 用途 |
 * |---|---|
 * | meeting | 目前的會議（輪詢更新） |
 * | reload() | 立刻重新讀取並重新開始輪詢（例：M05 送出重新產生後） |
 * | readOnly | 分享頁等唯讀情境（M18）。**所有可編輯元件必須遵守**：停用或不顯示修改操作 |
 * | processing | 會議處理中（queued／transcribing／summarizing）；此時修改類操作會被後端拒絕（409） |
 * | currentSec／setCurrentSec | 播放器目前位置（M03 更新，≤ 4 次／秒） |
 * | seek(sec)／setSeeker(fn) | 跳到音檔某秒；沒有播放器時什麼都不做。M03 以 setSeeker 提供實作 |
 * | jumpTo(src) | 點來源標籤：依序執行 result.jumpHandlers（基線＝切到逐字稿並標亮該句） |
 * | highlightIdx／setHighlightIdx、tab／setTab | 逐字稿標亮的句子、目前分頁 |
 * | run(fn, restartPolling?) | 執行一個操作：期間 busy=true，失敗時顯示 actionError（role="alert"） |
 * | health | /api/health 的金鑰與 FAKE_LLM 狀態 |
 * | editing／setEditing | 基線「編輯資料」表單是否打開 |
 */
import { createContext, useContext } from "react";
import type { Meeting, SourceRef } from "../api/types";

export type ResultTab = "summary" | "transcript";

export interface ResultContextValue {
  meeting: Meeting;
  reload: () => void;
  readOnly: boolean;
  processing: boolean;
  currentSec: number;
  setCurrentSec: (sec: number) => void;
  seek: (sec: number) => void;
  setSeeker: (fn: ((sec: number) => void) | null) => void;
  jumpTo: (src: SourceRef) => void;
  highlightIdx: number | null;
  setHighlightIdx: (idx: number | null) => void;
  tab: ResultTab;
  setTab: (tab: ResultTab) => void;
  busy: boolean;
  run: (fn: () => Promise<unknown>, restartPolling?: boolean) => Promise<void>;
  /** 局部更新畫面上的會議（例：勾選待辦後換成伺服器回傳的那一項），不重新讀取 */
  patchMeeting: (fn: (m: Meeting) => Meeting) => void;
  health: { llmConfigured: boolean; fakeLlm: boolean };
  editing: boolean;
  setEditing: (v: boolean) => void;
}

export const ResultContext = createContext<ResultContextValue | null>(null);

export function useResult(): ResultContextValue {
  const v = useContext(ResultContext);
  if (!v) throw new Error("useResult() 只能在結果頁（ResultContext）裡使用");
  return v;
}
