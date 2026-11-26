import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../../api/http";
import { loadDemoMeeting } from "./api";

/**
 * 「載入示範會議」按鈕：呼叫 POST /api/demo，成功後直接跳到新會議的結果頁。
 * type="button"：新增頁的槽位在 <form> 裡面，不能順便送出表單。載入中停用（防連點，每點一次就多一場會議）；
 * 失敗時顯示原因（role="alert"）並可再試。
 */
export default function LoadDemoButton({ label = "載入示範會議", className }: { label?: string; className?: string }) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onClick = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await loadDemoMeeting();
      navigate(`/meetings/${r.id}`);
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : "載入失敗，請稍後再試");
      setBusy(false);
    }
  };

  return (
    <>
      <button type="button" onClick={onClick} disabled={busy}
        className={className ?? "rounded-md border border-violet-300 bg-violet-50 px-4 py-2 text-sm font-medium text-violet-800 hover:bg-violet-100 disabled:cursor-not-allowed disabled:opacity-50"}>
        {busy ? "載入中…" : label}
      </button>
      {error && <p className="mt-2 text-sm text-red-700" role="alert">{error}</p>}
    </>
  );
}
