import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, deleteMeeting, listMeetings, type MeetingListItem } from "../api";
import type { Status } from "../api";
import Banner from "../components/Banner";
import ConfirmDialog from "../components/ConfirmDialog";
import { IconFileText, IconMic, IconPlus, IconTrash, IconUpload } from "../components/icons";
import Slot from "../components/Slot";
import StatusBadge, { isProcessing, STATUS_LABEL } from "../components/StatusBadge";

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
  const [toDelete, setToDelete] = useState<MeetingListItem | null>(null);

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

  // 有處理中的會議時每 3 秒自動刷新（以 id 為 key 原地更新，不會閃爍或讓版面跳動）
  const anyProcessing = items.some((m) => isProcessing(m.status));
  useEffect(() => {
    if (!anyProcessing) return;
    const t = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(t);
  }, [anyProcessing, load]);

  const onDelete = async (m: MeetingListItem) => {
    setToDelete(null);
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
  const clearFilters = () => { setOffset(0); setStatus(""); setExtraQuery({}); };

  const pages = Math.max(1, Math.ceil(total / PAGE));
  const page = Math.floor(offset / PAGE) + 1;

  return (
    <div className="space-y-10">
      <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-8">
        <div className="min-w-0">
          <h1 className="page-title-xl">會議<br className="hidden sm:block" />紀錄</h1>
          <p className="mt-6 max-w-md text-[15px] leading-7 text-ink-soft">逐字稿、摘要、待辦與決議都集中在這裡，每一項都能對回原始逐字稿。</p>
          <Link to="/new" className="btn-primary mt-6 hidden sm:inline-flex lg:hidden"><IconPlus />新增會議</Link>
        </div>
        <Ribbon items={items} />
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t-[3px] border-ink pt-5">
        <div className="flex items-center gap-2">
          <label htmlFor="status-filter" className="text-[13px] font-semibold text-ink-soft">狀態</label>
          <select id="status-filter" value={status} onChange={(e) => { setOffset(0); setStatus(e.target.value); }}
            className="field field-sm w-auto min-w-[8.5rem] pr-8">
            <option value="">全部</option>
            {FILTERS.map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </select>
        </div>
        <Slot name="list.filters" props={{ query: extraQuery, setQuery }} />
        {loaded && !error && <span className="ml-auto text-[13px] text-ink-soft">{filtered ? "符合條件 " : "共 "}{total} 場</span>}
      </div>

      {error && (
        <Banner tone="danger" role="alert" title="無法載入會議列表"
          actions={<button type="button" className="btn-secondary btn-sm" onClick={() => void load()}>重新載入</button>}>
          {error}
        </Banner>
      )}

      {!loaded ? (
        <ul className="border-b-[3px] border-ink" aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <li key={i} className="space-y-2.5 border-t-2 border-line-strong px-1 py-7 first:border-t-0">
              <div className="h-4 w-2/5 animate-softpulse rounded bg-steel-100" />
              <div className="h-3 w-3/5 animate-softpulse rounded bg-steel-50" />
            </li>
          ))}
        </ul>
      ) : items.length === 0 ? (
        error ? null : <EmptyState filtered={filtered} onClear={clearFilters} />
      ) : (
        <ul className="border-b-[3px] border-ink">
          {items.map((m) => {
            const busy = isProcessing(m.status);
            const [yy = "", mm = "", dd = ""] = m.meeting_date.split("-");
            return (
              <li key={m.id} className="relative grid grid-cols-[3.75rem_minmax(0,1fr)_auto] items-center gap-x-4 gap-y-3 border-t-2 border-line-strong px-2 py-6 transition-colors first:border-t-0 hover:bg-marker-soft sm:grid-cols-[6.5rem_minmax(0,1fr)_8rem_6rem_2.25rem] sm:gap-x-6 sm:px-3 sm:py-7">
                {/* 日期：大字數字就是這一列的「刻度」（完整日期在下方文字） */}
                <div aria-hidden="true" className="row-span-2 self-start text-ink sm:row-span-1 sm:self-center">
                  <span className="block font-display text-[44px] font-extrabold leading-[0.9] tracking-[-0.04em] sm:text-[64px]">{dd}</span>
                  <span className="mt-1.5 block text-xs font-bold tracking-wider text-steel-700">{yy}/{mm}</span>
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    {/* 整列可點：連結的 ::after 鋪滿整列；刪除鈕與徽章以 relative z-10 浮在上面 */}
                    <Link to={`/meetings/${m.id}`} className="text-[18px] font-extrabold leading-7 text-ink after:absolute sm:text-[22px] after:inset-0 ">{m.title}</Link>
                    <span className="relative z-10 inline-flex"><Slot name="list.rowBadges" props={{ meeting: m }} /></span>
                  </div>
                  <p className="mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-[13px] text-ink-soft">
                    <span>{m.meeting_date}</span>
                    <span className="min-w-0 truncate">參與者 {m.participants.length ? m.participants.join("、") : "未填"}</span>
                  </p>
                </div>
                {/* 窄螢幕：狀態與待辦進度併成一列；sm 以上各自一欄（contents）。欄寬固定，狀態更新時版面不跳動 */}
                <div className="col-span-2 col-start-2 row-start-2 flex items-center gap-4 sm:contents">
                  <div className="sm:justify-self-start"><StatusBadge status={m.status} /></div>
                  <div className="text-[13px] text-ink-soft">
                    {m.action_total > 0 && (
                      <div className="flex items-center gap-2 sm:block sm:space-y-1" title={`待辦完成 ${m.action_done}/${m.action_total}`}>
                        <span className="tabular-nums">待辦 {m.action_done}/{m.action_total}</span>
                        <div className="h-1 w-16 overflow-hidden rounded-full bg-steel-100 sm:w-full sm:max-w-[5rem]" aria-hidden="true">
                          <div className={`h-full rounded-full ${m.action_done === m.action_total ? "bg-ok-dot" : "bg-steel-500"}`}
                            style={{ width: `${Math.round((m.action_done / m.action_total) * 100)}%` }} />
                        </div>
                      </div>
                    )}
                  </div>
                </div>
                <button type="button" onClick={() => setToDelete(m)} disabled={busy}
                  title={busy ? "處理中無法刪除" : "刪除會議"} aria-label={`刪除會議：${m.title}`}
                  className="btn-icon relative z-10 col-start-3 row-start-1 justify-self-end hover:bg-bad-bg hover:text-bad-text sm:col-start-5">
                  <IconTrash />
                </button>
              </li>
            );
          })}
        </ul>
      )}

      {total > PAGE && (
        <div className="flex items-center justify-center gap-3 text-sm text-ink-soft">
          <button type="button" disabled={offset === 0} onClick={() => setOffset(offset - PAGE)} className="btn-secondary btn-sm">上一頁</button>
          <span className="tabular-nums">第 {page} / {pages} 頁（共 {total} 場）</span>
          <button type="button" disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)} className="btn-secondary btn-sm">下一頁</button>
        </div>
      )}

      {/* 手機版把主要動作放在底部，拇指好按（桌面版在標題旁） */}
      {loaded && items.length > 0 && <Link to="/new" className="btn-primary w-full sm:hidden"><IconPlus />新增會議</Link>}

      {toDelete && (
        <ConfirmDialog tone="danger" title={`刪除「${toDelete.title}」？`} confirmLabel="刪除會議"
          description="逐字稿、摘要、待辦、決議與音檔都會一併刪除，無法復原。"
          onConfirm={() => void onDelete(toDelete)} onClose={() => setToDelete(null)} />
      )}
    </div>
  );
}

/** 空狀態：區分「沒有符合條件」與「尚未建立任何會議」；list.empty 槽位（M06 的載入示範）照舊。 */
function EmptyState({ filtered, onClear }: { filtered: boolean; onClear: () => void }) {
  return (
    <div className="rounded-2xl border-[1.5px] border-dashed border-line-strong bg-white px-6 py-14 text-center">
      <p className="font-display text-2xl font-extrabold tracking-tight">{filtered ? "沒有符合條件的會議" : "還沒有任何會議"}</p>
      {filtered ? (
        <>
          <p className="mx-auto mt-1.5 max-w-sm text-sm text-ink-soft">換一個狀態試試，或清除篩選條件查看全部會議。</p>
          <button type="button" onClick={onClear} className="btn-secondary mt-5">清除篩選</button>
        </>
      ) : (
        <>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-ink-soft">建立第一場會議，系統會產生逐字稿、摘要、待辦與決議。</p>
          <ul className="mx-auto mt-6 flex max-w-lg flex-col gap-3 text-left text-sm text-ink-soft sm:flex-row sm:justify-center sm:gap-6">
            <li className="flex items-center gap-2"><IconUpload className="h-4 w-4 text-steel-600" />上傳音檔</li>
            <li className="flex items-center gap-2"><IconMic className="h-4 w-4 text-steel-600" />直接錄音</li>
            <li className="flex items-center gap-2"><IconFileText className="h-4 w-4 text-steel-600" />貼上逐字稿</li>
          </ul>
          <Link to="/new" className="btn-primary mt-6"><IconPlus />新增會議</Link>
        </>
      )}
      <Slot name="list.empty" props={{ filtered }} />
    </div>
  );
}


/** 會議色條：每一條是一場會議（由舊到新），高度＝待辦數量，顏色＝狀態。裝飾性資料圖，不含任何互動或文字資訊。 */
function Ribbon({ items }: { items: MeetingListItem[] }) {
  if (items.length === 0) return null;
  const chrono = [...items].reverse().slice(-24);
  const max = Math.max(4, ...chrono.map((m) => m.action_total));
  const tone = (m: MeetingListItem) =>
    m.status === "failed" ? "bg-bad-dot" : isProcessing(m.status) ? "bg-primary animate-softpulse"
      : m.status === "transcribed" ? "bg-steel-400" : m.action_total > 0 && m.action_done === m.action_total ? "bg-marker" : "bg-ink";
  return (
    <div aria-hidden="true" className="flex h-32 items-end gap-1.5 sm:h-40 sm:gap-2">
      {chrono.map((m) => (
        <span key={m.id} className={`w-2.5 rounded-full sm:w-3 ${tone(m)}`}
          style={{ height: `${Math.round(22 + (m.action_total / max) * 78)}%` }} />
      ))}
    </div>
  );
}
