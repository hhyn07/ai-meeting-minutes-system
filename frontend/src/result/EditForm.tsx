import { FormEvent, useState } from "react";
import { updateMeeting, type Meeting } from "../api";

/** 基線「編輯資料」表單（標題、日期、參與者）。自 v0.3 的 MeetingResult.tsx 原樣搬出。 */
export default function EditForm({ meeting, onCancel, onSaved }: {
  meeting: Meeting; onCancel: () => void;
  onSaved: (patch: Pick<Meeting, "title" | "meeting_date" | "participants">) => void;
}) {
  const [title, setTitle] = useState(meeting.title);
  const [date, setDate] = useState(meeting.meeting_date);
  const [participants, setParticipants] = useState(meeting.participants.join(", "));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await updateMeeting(meeting.id, { title, meeting_date: date, participants });
      onSaved({
        title: title.trim(), meeting_date: date,
        participants: participants.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "儲存失敗");
      setSaving(false);
    }
  };
  const input = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm";
  return (
    <form onSubmit={submit} className="grid gap-3 rounded-lg border bg-white p-5 sm:grid-cols-2">
      <label className="sm:col-span-2"><span className="mb-1 block text-sm font-medium">標題</span>
        <input className={input} value={title} maxLength={100} onChange={(e) => setTitle(e.target.value)} /></label>
      <label><span className="mb-1 block text-sm font-medium">日期</span>
        <input type="date" className={input} value={date} onChange={(e) => setDate(e.target.value)} required /></label>
      <label><span className="mb-1 block text-sm font-medium">參與者（逗號分隔）</span>
        <input className={input} value={participants} onChange={(e) => setParticipants(e.target.value)} /></label>
      {error && <p className="text-sm text-red-700 sm:col-span-2" role="alert">{error}</p>}
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={saving} className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60">儲存</button>
        <button type="button" onClick={onCancel} className="rounded-md border px-4 py-2 text-sm">取消</button>
      </div>
    </form>
  );
}
