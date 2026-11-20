import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, createMeeting, getHealth } from "../api";
import PrivacyNotice from "../components/PrivacyNotice";
import Slot from "../components/Slot";
import Recorder from "../components/Recorder";
import { stemOf, todayISO } from "../format";

// 與後端預設一致（MAX_UPLOAD_MB / MAX_DURATION_MIN / MAX_TRANSCRIPT_KB）；後端仍會再驗一次
const MAX_MB = 120;
const PICKER_EXTS = [".mp3", ".m4a", ".wav"];
const TRANSCRIPT_EXTS = [".txt", ".srt", ".vtt"];
const MAX_TRANSCRIPT_MB = 2;

type Tab = "upload" | "record" | "paste";

const extOf = (name: string) => (name.includes(".") ? name.slice(name.lastIndexOf(".")).toLowerCase() : "");

export default function NewMeeting() {
  const navigate = useNavigate();
  const [tab, setTab] = useState<Tab>("upload");
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(todayISO());
  const [participants, setParticipants] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [recFile, setRecFile] = useState<File | null>(null);
  const [tFile, setTFile] = useState<File | null>(null);
  const [tText, setTText] = useState("");
  const [keepAudio, setKeepAudio] = useState(true);
  const [summarize, setSummarize] = useState(true);
  const [fileError, setFileError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [llmConfigured, setLlmConfigured] = useState(true);
  const [extra, setExtraState] = useState<Record<string, string>>({});   // new.* 槽位的模組欄位
  const titleTouched = useRef(false);

  const setExtra = useCallback((name: string, value: string | null) => {
    setExtraState((cur) => {
      const next = { ...cur };
      if (value === null) delete next[name];
      else next[name] = value;
      return next;
    });
  }, []);

  useEffect(() => {
    getHealth().then((h) => setLlmConfigured(h.llm_configured || Boolean(h.fake_llm))).catch(() => {});
  }, []);

  const fill = (name: string) => {
    if (!titleTouched.current) setTitle(stemOf(name));
  };

  const onPickAudio = (f: File | null) => {
    setFileError(null);
    setUploadFile(null);
    if (!f) return;
    const ext = extOf(f.name);
    if (!PICKER_EXTS.includes(ext)) return setFileError(`不支援的格式「${ext}」，請選擇 mp3、m4a 或 wav 檔案`);
    if (f.size > MAX_MB * 1024 * 1024) return setFileError(`檔案 ${(f.size / 1024 / 1024).toFixed(1)} MB，超過 ${MAX_MB} MB 上限`);
    setUploadFile(f);
    fill(f.name);
  };

  const onPickTranscript = (f: File | null) => {
    setFileError(null);
    setTFile(null);
    if (!f) return;
    const ext = extOf(f.name);
    if (!TRANSCRIPT_EXTS.includes(ext)) return setFileError(`不支援的格式「${ext}」，請選擇 .txt、.srt 或 .vtt 檔案`);
    if (f.size > MAX_TRANSCRIPT_MB * 1024 * 1024) return setFileError(`逐字稿超過 ${MAX_TRANSCRIPT_MB} MB 上限`);
    setTFile(f);
    setTText("");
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

  const audio = tab === "upload" ? uploadFile : tab === "record" ? recFile : null;
  const hasInput = tab === "paste" ? Boolean(tFile || tText.trim()) : Boolean(audio);
  const participantCount = participants.split(/[,，]/).filter((s) => s.trim()).length;
  const needsKey = tab !== "paste" || summarize;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!hasInput) return setError(tab === "upload" ? "請先選擇音檔" : tab === "record" ? "請先完成錄音" : "請貼上逐字稿或選擇逐字稿檔案");
    let t = title.trim();
    if (!t && tab === "paste") t = `逐字稿 ${date}`;
    if (!t) return setError("標題為必填");
    if (t.length > 100) return setError("標題不可超過 100 字");
    if (participantCount > 20) return setError("參與者最多 20 人");
    setSubmitting(true);
    try {
      const r = await createMeeting({
        audio: audio ?? undefined,
        transcriptFile: tab === "paste" ? tFile ?? undefined : undefined,
        transcriptText: tab === "paste" && !tFile ? tText : undefined,
        title: t, meetingDate: date, participants, keepAudio, summarize, extra,
      });
      navigate(`/meetings/${r.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "送出失敗，請稍後再試");
      setSubmitting(false);
    }
  };

  const input = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500";
  const tabs: [Tab, string][] = [["upload", "上傳音檔"], ["record", "直接錄音"], ["paste", "貼上逐字稿"]];

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">新增會議記錄</h1>
        <p className="mt-1 text-sm text-slate-500">轉好的逐字稿會立刻顯示、可下載，不必等摘要；摘要、待辦與決議隨後產生。</p>
      </div>

      {!llmConfigured && needsKey && (
        <p className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">
          伺服器尚未設定 GEMINI_API_KEY，語音轉文字與摘要都無法執行。請在 .env 填入金鑰並重新啟動服務。
          {tab === "paste" ? "（貼上逐字稿時，取消勾選「產生摘要」則不需要金鑰。）" : ""}
        </p>
      )}

      <section className="grid gap-4 rounded-lg border bg-white p-5 sm:grid-cols-2">
        <label className="sm:col-span-2">
          <span className="mb-1 block text-sm font-medium">標題 <span className="text-red-600">*</span></span>
          <input className={input} value={title} maxLength={100} placeholder={tab === "paste" ? "預設為「逐字稿 日期」" : "預設為檔名"}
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
          {tabs.map(([k, label]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => { setTab(k); setFileError(null); }}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${tab === k ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
              {label}
            </button>
          ))}
        </div>

        {tab === "upload" && (
          <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6">
            <input type="file" accept={PICKER_EXTS.join(",")} onChange={(e) => onPickAudio(e.target.files?.[0] ?? null)}
              className="block w-full text-sm file:mr-4 file:rounded-md file:border-0 file:bg-indigo-50 file:px-4 file:py-2 file:text-indigo-700 hover:file:bg-indigo-100" />
            <p className="mt-2 text-xs text-slate-500">支援 mp3、m4a、wav；單檔上限 {MAX_MB} MB、60 分鐘。</p>
            {uploadFile && <p className="mt-2 text-sm text-slate-700">已選擇：{uploadFile.name}（{(uploadFile.size / 1024 / 1024).toFixed(1)} MB）</p>}
          </div>
        )}
        {tab === "record" && <Recorder onChange={onRecorded} />}
        {tab === "paste" && (
          <div className="space-y-3 rounded-lg border border-dashed border-slate-300 bg-white p-6">
            <textarea className={`${input} h-48`} value={tText} disabled={Boolean(tFile)} onChange={(e) => setTText(e.target.value)}
              placeholder={"直接貼上逐字稿。可含 [mm:ss] 時間，也可以是「名字：內容」的對話格式。"} aria-label="逐字稿內容" />
            <div className="flex flex-wrap items-center gap-3">
              <input type="file" accept={TRANSCRIPT_EXTS.join(",")} onChange={(e) => onPickTranscript(e.target.files?.[0] ?? null)}
                className="block text-sm file:mr-4 file:rounded-md file:border-0 file:bg-indigo-50 file:px-4 file:py-2 file:text-indigo-700 hover:file:bg-indigo-100" />
              {tFile && <span className="text-sm text-slate-700">已選擇：{tFile.name}（改用此檔案，文字框已停用）</span>}
            </div>
            <p className="text-xs text-slate-500">支援 .txt、.srt、.vtt（UTF-8，上限 {MAX_TRANSCRIPT_MB} MB）。沒有時間戳記的逐字稿，來源會以句編號（#n）顯示。</p>
          </div>
        )}
        {fileError && <p className="mt-2 text-sm text-red-600" role="alert">{fileError}</p>}
        <Slot name="new.inputTabs" props={{ tab, extra, setExtra }} />
      </section>

      <section className="space-y-2 rounded-lg border bg-white p-5 text-sm">
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" checked={summarize} onChange={(e) => setSummarize(e.target.checked)} />
          <span>逐字稿完成後自動產生摘要、待辦與決議
            <span className="block text-xs text-slate-500">取消勾選則只產生逐字稿，之後可在結果頁按「產生摘要」。</span></span>
        </label>
        {tab !== "paste" && (
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" checked={keepAudio} onChange={(e) => setKeepAudio(e.target.checked)} />
            <span>處理完成後保留音檔
              <span className="block text-xs text-slate-500">取消勾選則完成後自動刪除本機音檔（處理失敗時會保留以便重試）。</span></span>
          </label>
        )}
        <Slot name="new.options" props={{ tab, extra, setExtra }} />
      </section>

      <PrivacyNotice audio={tab !== "paste"} />

      {error && <p className="rounded-md bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{error}</p>}

      <button type="submit" disabled={submitting || !hasInput}
        className="rounded-md bg-indigo-600 px-6 py-2.5 font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300">
        {submitting ? "送出中…" : "送出"}
      </button>
    </form>
  );
}
