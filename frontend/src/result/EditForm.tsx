import { FormEvent, useState } from "react";
import { updateMeeting, type Meeting } from "../api";
import ParticipantsField, { parseNames } from "../components/ParticipantsField";

/** 基線「編輯資料」表單（標題、日期、參與者）。 */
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
      const names = parseNames(participants);
      await updateMeeting(meeting.id, { title, meeting_date: date, participants: names.join(", ") });
      onSaved({ title: title.trim(), meeting_date: date, participants: names });
    } catch (err) {
      setError(err instanceof Error ? err.message : "儲存失敗");
      setSaving(false);
    }
  };
  return (
    <form onSubmit={submit} className="grid gap-5 rounded-lg border bg-white p-5 shadow-raised sm:grid-cols-2 sm:p-6">
      <p className="text-sm font-semibold sm:col-span-2">編輯會議資料</p>
      <div className="sm:col-span-2">
        <label htmlFor="edit-title" className="label">標題</label>
        <input id="edit-title" className="field" value={title} maxLength={100} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div>
        <label htmlFor="edit-date" className="label">日期</label>
        <input id="edit-date" type="date" className="field" value={date} onChange={(e) => setDate(e.target.value)} required />
      </div>
      <div className="sm:col-span-2">
        <ParticipantsField value={participants} onChange={setParticipants} />
      </div>
      {error && <p className="text-sm text-bad-text sm:col-span-2" role="alert">{error}</p>}
      <div className="flex flex-col-reverse gap-2 sm:col-span-2 sm:flex-row sm:justify-end">
        <button type="button" onClick={onCancel} className="btn-secondary">取消</button>
        <button type="submit" disabled={saving} className="btn-primary">儲存</button>
      </div>
    </form>
  );
}
