/** M05 的 API 呼叫（規格書 §5.7）。錯誤一律是 ApiError（統一格式，K10），訊息可直接顯示給使用者。 */
import { enc, jsonBody, request } from "../../api/http";
import type { Status } from "../../api/types";

declare module "../../api/types" {
  interface Meeting {
    /** 逐字稿修改時間晚於摘要產生時間（M08 寫入 transcript_edited_at 後才可能為 true） */
    summary_stale?: boolean;
    /** 摘要最近一次產生的時間（ISO 8601，UTC）；沒有摘要為 null */
    generated_at?: string | null;
  }
  // 以下欄位 M04 也有宣告（型別完全相同；介面合併允許重複宣告同型別）。這裡再宣告一次，
  // 是為了沒有 M04 時本模組仍可獨立通過型別檢查（M05 對 M04 只有軟依賴）。
  interface Summary {
    /** K4：概要或重點被人工改過 */
    edited_by_user?: boolean;
  }
  interface ActionItem {
    due_date?: string | null;
    edited_by_user?: boolean;
    is_new?: boolean;
    origin?: "ai" | "manual";
  }
  interface Decision {
    edited_by_user?: boolean;
    is_new?: boolean;
    origin?: "ai" | "manual";
  }
}

export interface RegenerateAccepted { id: string; status: Status }

/**
 * 重新產生摘要、待辦與決議。202 後狀態為 summarizing（done 的會議）或 queued（失敗且沒有摘要的會議，等同重試）。
 * rewriteSummary＝true 時，連人工改過的概要與重點也一併重寫；待辦與決議的人工內容無論如何都會保留。
 */
export const regenerateMeeting = (id: string, rewriteSummary = false) =>
  request<RegenerateAccepted>(`/api/meetings/${enc(id)}/regenerate`, jsonBody("POST", { rewrite_summary: rewriteSummary }));
