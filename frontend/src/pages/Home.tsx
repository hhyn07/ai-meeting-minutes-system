import { FormEvent, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, createMeeting } from "../api";
import Recorder from "../components/Recorder";
import { stemOf, todayISO } from "../format";

// 與後端預設一致（MAX_UPLOAD_MB / MAX_DURATION_MIN）；後端仍會再驗一次
const MAX_MB = 120;
const PICKER_EXTS = [".mp3", ".m4a", ".wav"];

type Tab = "upload" | "record";

export default function Home() {
  const navigate = useNavigate();
  const [tab, setTab] = useState<Tab>("upload");
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(todayISO());
  const [participants, setParticipants] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [recFile, setRecFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const titleTouched = useRef(false);

  const fill = (name: string) => {
    if (!titleTouched.current) setTitle(stemOf(name));
  };

  const onPick = (f: File | null) => {
    setFileError(null);
    setUploadFile(null);
    if (!f) return;
    const ext = f.name.slice(f.name.lastIndexOf(".")).toLowerCase();
    if (!PICKER_EXTS.includes(ext)) {
      setFileError(`不支援的格式「${ext}」，請選擇 mp3、m4a 或 wav 檔案`);
      return;
    }
    if (f.size > MAX_MB * 1024 * 1024) {
      setFileError(`檔案 ${(f.size / 1024 / 1024).toFixed(1)} MB，超過 ${MAX_MB} MB 上限`);
      return;
    }
    setUploadFile(f);
    fill(f.name);
  };

  const onRecorded = (f: File | null) => {
    setRecFile(f);
    if (f && !titleTouched.current) {
      const d = new Date();
      const p = (n: number) => String(n).padStart(2, "0");
      setTitle(`錄音 ${todayISO()} ${p(d.getHours())}:${p(d.getMinutes())}`);
    }
  };

  const file = tab === "upload" ? uploadFile : recFile;
  const participantCount = participants.split(/[,，]/).filter((s) => s.trim()).length;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!file) return setError(tab === "upload" ? "請先選擇音檔" : "請先完成錄音");
    const t = title.trim();
    if (!t) return setError("標題為必填");
    if (t.length > 100) return setError("標題不可超過 100 字");
    if (participantCount > 20) return setError("參與者最多 20 人");
    setSubmitting(true);
    try {
      const r = await createMeeting({ file, title: t, meetingDate: date, participants });
      navigate(`/meetings/${r.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "送出失敗，請稍後再試");
      setSubmitting(false);
    }
  };

  const input = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500";

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">新增會議記錄</h1>
        <p className="mt-1 text-sm text-slate-500">上傳或錄下會議音檔，系統會自動產生逐字稿、摘要、待辦與決議。</p>
      </div>

      <section className="grid gap-4 rounded-lg border bg-white p-5 sm:grid-cols-2">
        <label className="sm:col-span-2">
          <span className="mb-1 block text-sm font-medium">標題 <span className="text-red-600">*</span></span>
          <input className={input} value={title} maxLength={100} placeholder="預設為檔名"
            onChange={(e) => { titleTouched.current = true; setTitle(e.target.value); }} />
        </label>
        <label>
          <span className="mb-1 block text-sm font-medium">日期</span>
          <input type="date" className={input} value={date} onChange={(e) => setDate(e.target.value)} required />
        </label>
        <label>
          <span className="mb-1 block text-sm font-medium">參與者（選填，逗號分隔，最多 20 人）</span>
          <input className={input} value={participants} placeholder="小明, 小華" onChange={(e) => setParticipants(e.target.value)} />
          {participantCount > 20 && <span className="text-xs text-red-600">目前 {participantCount} 人，超過 20 人上限</span>}
        </label>
      </section>

      <section>
        <div role="tablist" className="mb-3 flex gap-1 border-b">
          {([["upload", "上傳音檔"], ["record", "直接錄音"]] as const).map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${tab === k ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
              {label}
            </button>
          ))}
        </div>

        {tab === "upload" ? (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6">
            <input type="file" accept={PICKER_EXTS.join(",")} onChange={(e) => onPick(e.target.files?.[0] ?? null)}
              className="block w-full text-sm file:mr-4 file:rounded-md file:border-0 file:bg-indigo-50 file:px-4 file:py-2 file:text-indigo-700 hover:file:bg-indigo-100" />
            <p className="mt-2 text-xs text-slate-500">支援 mp3、m4a、wav；單檔上限 {MAX_MB} MB、60 分鐘。</p>
            {uploadFile && <p className="mt-2 text-sm text-slate-700">已選擇：{uploadFile.name}（{(uploadFile.size / 1024 / 1024).toFixed(1)} MB）</p>}
            {fileError && <p className="mt-2 text-sm text-red-600" role="alert">{fileError}</p>}
          </div>
        ) : (
          <Recorder onChange={onRecorded} />
        )}
      </section>

      {error && <p className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{error}</p>}

      <button type="submit" disabled={submitting || !file}
        className="rounded-md bg-indigo-600 px-6 py-2.5 font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300">
        {submitting ? "上傳中…" : "送出"}
      </button>
    </form>
  );
}
