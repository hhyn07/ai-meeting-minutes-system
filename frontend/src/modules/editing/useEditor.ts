/**
 * M04：樂觀更新的共用邏輯。每個區塊各用一個 useEditor()，所以錯誤訊息（role="alert"）出現在發生錯誤的區塊旁邊。
 *
 * commit()：先套用樂觀更新 → 送出請求 → 成功以伺服器回應為準；失敗還原並設定 error。
 * 同一個 key 同時只允許一個進行中的請求（連點、快速連續編輯同一項會被忽略），不同項目可以同時進行。
 * 還原只針對「這一項」（rollback 由呼叫端提供），不會把其他進行中的編輯一起洗掉。
 */
import { useCallback, useRef, useState } from "react";
import type { Meeting } from "../../api/types";
import { useResult } from "../../result/ResultContext";

export interface CommitOptions<T> {
  /** 同一個 key 同時只送一個請求（例：`a:12`、`keyPoints`） */
  key: string;
  optimistic: (m: Meeting) => Meeting;
  rollback: (m: Meeting) => Meeting;
  send: () => Promise<T>;
  /** 成功後以伺服器回應更新畫面；省略＝保留樂觀更新的結果 */
  apply?: (m: Meeting, result: T) => Meeting;
}

export function useEditor() {
  const { meeting, patchMeeting, readOnly, processing } = useResult();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<ReadonlySet<string>>(new Set());
  const inflight = useRef(new Set<string>());   // 同步判斷：state 尚未更新前的連點也擋得住

  // 停用原因（K8：readOnly 與 processing 必須停用並說明）
  const reason = readOnly ? "唯讀模式，無法編輯"
    : processing ? "會議處理中，無法編輯"
      : meeting.status !== "done" ? "會議尚未完成，無法編輯" : null;

  const commit = useCallback(async <T,>(o: CommitOptions<T>): Promise<boolean> => {
    if (inflight.current.has(o.key)) return false;
    inflight.current.add(o.key);
    setPending(new Set(inflight.current));
    setError(null);
    patchMeeting(o.optimistic);
    try {
      const result = await o.send();
      if (o.apply) patchMeeting((m) => o.apply!(m, result));
      return true;
    } catch (e) {
      patchMeeting(o.rollback);
      setError(e instanceof Error ? e.message : "儲存失敗");
      return false;
    } finally {
      inflight.current.delete(o.key);
      setPending(new Set(inflight.current));
    }
  }, [patchMeeting]);

  return {
    meeting, error, clearError: () => setError(null), reason, disabled: reason !== null,
    isPending: (key: string) => pending.has(key), commit,
  };
}

let tempSeq = 0;
/** 樂觀新增項目的暫時 id（負數；伺服器的 id 一定是正整數）。 */
export const nextTempId = (): number => -(++tempSeq);
