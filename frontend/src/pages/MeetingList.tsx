import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, deleteMeeting, listMeetings, type MeetingListItem } from "../api";
import Slot from "../components/Slot";
import StatusBadge, { isProcessing, STATUS_LABEL } from "../components/StatusBadge";
import type { Status } from "../api";

const PAGE = 20;
const FILTERS: Status[] = ["queued", "transcribing", "summarizing", "transcribed", "done", "failed"];

export default function MeetingList() {
  const [items, setItems] = useState<MeetingListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [status, setStatus] = useState("");
  const [extraQuery, setExtraQuery] = useState<Record<string, string>>({});   // list.filters 的模組篩選
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    try {
      const r = await listMeetings({ limit: PAGE, offset, status: status || undefined, extra: extraQuery });
      setItems(r.items);
      setTotal(r.total);
      setError(null);
      if (r.items.length === 0 && offset > 0) setOffset(Math.max(0, offset - PAGE));
    } catch (e) {
      setError(e instanceof Error ? e.message : "讀取失敗");
    } finally {
      setLoaded(true);
    }
  }, [offset, status, extraQuery]);

  useEffect(() => {
    void load();
  }, [load]);

  // 有處理中的會議時每 3 秒自動刷新
  const anyProcessing = items.some((m) => isProcessing(m.status));
  useEffect(() => {
    if (!anyProcessing) return;
    const t = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(t);
  }, [anyProcessing, load]);

  const onDelete = async (m: MeetingListItem) => {
    if (!window.confirm(`確定要刪除「${m.title}」嗎？逐字稿、摘要、待辦、決議與音檔都會一併刪除，無法復原。`)) return;
    try {
      await deleteMeeting(m.id);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "刪除失敗");
    }
  };

  const setQuery = useCallback((name: string, value: string | null) => {
    setOffset(0);
    setExtraQuery((q) => {
      const next = { ...q };
      if (value === null || value === "") delete next[name];
      else next[name] = value;
      return next;
    });
  }, []);
  const filtered = Boolean(status) || Object.keys(extraQuery).length > 0;

  const pages = Math.max(1, Math.ceil(total / PAGE));
  const page = Math.floor(offset / PAGE) + 1;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-semibold">會議列表</h1>
        <div className="flex items-center gap-3">
          <label className="text-sm text-slate-600">
            狀態{" "}
            <select value={status} onChange={(e) => { setOffset(0); setStatus(e.target.value); }}
              className="rounded-md border border-slate-300 bg-white px-2 py-1">
              <option value="">全部</option>
              {FILTERS.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
            </select>
          </label>
          <Slot name="list.filters" props={{ query: extraQuery, setQuery }} />
          <Link to="/new" className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">新增會議</Link>
        </div>
      </div>

      {error && <p className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{error}</p>}

      {loaded && items.length === 0 && !error ? (
        <div className="rounded-lg border border-dashed bg-white p-10 text-center">
          <p className="font-medium">{filtered ? "沒有符合條件的會議" : "還沒有任何會議"}</p>
          <p className="mt-1 text-sm text-slate-500">上傳音檔、直接錄音，或貼上逐字稿，就能產生逐字稿、摘要、待辦與決議。</p>
          <Link to="/new" className="mt-4 inline-block rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700">新增會議</Link>
          <Slot name="list.empty" props={{ filtered }} />
        </div>
      ) : (
        <ul className="divide-y rounded-lg border bg-white">
          {items.map((m) => (
            <li key={m.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Link to={`/meetings/${m.id}`} className="font-medium text-indigo-700 hover:underline">{m.title}</Link>
                  <StatusBadge status={m.status} />
                  <Slot name="list.rowBadges" props={{ meeting: m }} />
                </div>
                <p className="mt-0.5 text-sm text-slate-500">
                  {m.meeting_date}　參與者：{m.participants.length ? m.participants.join("、") : "未填"}
                  {m.action_total > 0 && <>　待辦 {m.action_done}/{m.action_total}</>}
                </p>
              </div>
              <button type="button" onClick={() => onDelete(m)} disabled={isProcessing(m.status)}
                title={isProcessing(m.status) ? "處理中無法刪除" : ""}
                className="rounded-md border border-red-200 px-3 py-1.5 text-sm text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-40">
                刪除
              </button>
            </li>
          ))}
        </ul>
      )}

      {total > PAGE && (
        <div className="flex items-center justify-center gap-3 text-sm">
          <button type="button" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}
            className="rounded-md border px-3 py-1.5 disabled:opacity-40">上一頁</button>
          <span>第 {page} / {pages} 頁（共 {total} 場）</span>
          <button type="button" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}
            className="rounded-md border px-3 py-1.5 disabled:opacity-40">下一頁</button>
        </div>
      )}
    </div>
  );
}
