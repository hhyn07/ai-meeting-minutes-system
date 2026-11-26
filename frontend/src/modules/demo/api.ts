/** M06 的 API 呼叫（規格書 §5.8）。錯誤一律是 ApiError（統一格式，K10），訊息可直接顯示給使用者。 */
import { request } from "../../api/http";
import type { Status } from "../../api/types";

// 以下宣告與 M02／M04／M05 的 api.ts 完全相同（介面合併允許重複宣告同型別）。這裡再宣告一次，
// 是為了沒有那些模組時，本模組（Mock 與測試）仍可獨立通過型別檢查（M06 對它們只有軟依賴）。
declare module "../../api/types" {
  interface Meeting {
    summary_stale?: boolean;
    generated_at?: string | null;
  }
  interface Summary {
    open_questions?: TextItem[];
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

export interface DemoStatus { enabled: boolean }
export interface DemoLoaded { id: string; status: Status }

/** DEMO_MODE 有沒有開（後端 GET /api/demo）。 */
export const getDemoStatus = () => request<DemoStatus>("/api/demo");

/** 載入一場新的示範會議（每次都是全新的一場）。DEMO_MODE 沒開時後端回 403 DEMO_DISABLED。 */
export const loadDemoMeeting = () => request<DemoLoaded>("/api/demo", { method: "POST" });
