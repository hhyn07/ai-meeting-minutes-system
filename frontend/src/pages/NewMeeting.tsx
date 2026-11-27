import { FormEvent, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, createMeeting, getHealth } from "../api";
import Banner from "../components/Banner";
import { DropZone, FileCard } from "../components/FilePicker";
import { IconFileText, IconMic, IconUpload } from "../components/icons";
import ParticipantsField, { MAX_PARTICIPANTS, parseNames } from "../components/ParticipantsField";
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
  const participantCount = parseNames(participants).length;
  const needsKey = tab !== "paste" || summarize;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!hasInput) return setError(tab === "upload" ? "請先選擇音檔" : tab === "record" ? "請先完成錄音" : "請貼上逐字稿或選擇逐字稿檔案");
    let t = title.trim();
    if (!t && tab === "paste") t = `逐字稿 ${date}`;
    if (!t) return setError("標題為必填");
    if (t.length > 100) return setError("標題不可超過 100 字");
    if (participantCount > MAX_PARTICIPANTS) return setError("參與者最多 20 人");
    setSubmitting(true);
    try {
      const r = await createMeeting({
        audio: audio ?? undefined,
        transcriptFile: tab === "paste" ? tFile ?? undefined : undefined,
        transcriptText: tab === "paste" && !tFile ? tText : undefined,
        title: t, meetingDate: date, participants: parseNames(participants).join(", "), keepAudio, summarize, extra,
      });
      navigate(`/meetings/${r.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "送出失敗，請稍後再試");
      setSubmitting(false);
    }
  };

  const tabs: [Tab, string, typeof IconUpload][] = [["upload", "上傳音檔", IconUpload], ["record", "直接錄音", IconMic], ["paste", "貼上逐字稿", IconFileText]];
  const audioAccept = PICKER_EXTS.join(",");
  const transcriptAccept = TRANSCRIPT_EXTS.join(",");
  const missingHint = tab === "upload" ? "請先選擇音檔" : tab === "record" ? "請先完成錄音" : "請貼上逐字稿或選擇逐字稿檔案";

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <div>
        <h1 className="page-title-xl">新增會議記錄</h1>
        <p className="mt-1.5 max-w-3xl text-base text-ink-soft">轉好的逐字稿會立刻顯示、可下載，不必等摘要；摘要、待辦與決議隨後產生。</p>
      </div>

      {!llmConfigured && needsKey && (
        <Banner tone="danger" role="alert" title="伺服器尚未設定 Gemini 金鑰">
          伺服器尚未設定 GEMINI_API_KEY，語音轉文字與摘要都無法執行。請在 .env 填入金鑰並重新啟動服務。
          {tab === "paste" ? "（貼上逐字稿時，取消勾選「產生摘要」則不需要金鑰。）" : ""}
        </Banner>
      )}

      <div className="grid items-start gap-x-10 gap-y-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <div>
      <FormSection title="會議內容" desc="選擇要處理的來源。音檔支援拖放。">
        <div role="tablist" aria-label="輸入方式" className="seg mb-3">
          {tabs.map(([k, label, Icon]) => (
            <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => { setTab(k); setFileError(null); }}
              className="seg-item">
              <Icon className="h-4 w-4" />{label}
            </button>
          ))}
        </div>

        <div role="tabpanel">
          {tab === "upload" && (uploadFile ? (
            <FileCard file={uploadFile} accept={audioAccept} onReplace={onPickAudio} onRemove={() => onPickAudio(null)} />
          ) : (
            <DropZone accept={audioAccept} onFile={onPickAudio} title="拖曳音檔到這裡"
              hint={<>支援 MP3、M4A、WAV；單檔上限 {MAX_MB} MB、60 分鐘</>} />
          ))}
          {tab === "record" && <Recorder onChange={onRecorded} />}
          {tab === "paste" && (
            <div className="space-y-3">
              <textarea className="field min-h-[12rem] resize-y text-base leading-7" value={tText} disabled={Boolean(tFile)} onChange={(e) => setTText(e.target.value)}
                placeholder={"直接貼上逐字稿。可含 [mm:ss] 時間，也可以是「名字：內容」的對話格式。"} aria-label="逐字稿內容" />
              {tFile ? (
                <FileCard file={tFile} accept={transcriptAccept} onReplace={onPickTranscript} onRemove={() => onPickTranscript(null)}
                  extra="　改用此檔案，文字框已停用" />
              ) : (
                <div className="flex flex-wrap items-center gap-3">
                  <label className="btn-secondary btn-sm cursor-pointer focus-within:ring-2 focus-within:ring-steel-600/30">
                    <IconUpload />上傳逐字稿檔案
                    <input type="file" accept={transcriptAccept} className="sr-only" onChange={(e) => { onPickTranscript(e.target.files?.[0] ?? null); e.target.value = ""; }} />
                  </label>
                  <span className="hint">支援 .txt、.srt、.vtt（UTF-8，上限 {MAX_TRANSCRIPT_MB} MB）。沒有時間戳記的逐字稿，來源會以句編號（#n）顯示。</span>
                </div>
              )}
            </div>
          )}
          {fileError && <p className="mt-3 text-sm text-bad-text" role="alert">{fileError}</p>}
          <Slot name="new.inputTabs" props={{ tab, extra, setExtra }} />
        </div>
      </FormSection>

      </div>
      <div>
      <FormSection title="會議資訊" desc="標題預設取自檔名；日期預設為今天。">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label htmlFor="meeting-title" className="label">標題 <span className="text-bad-text" aria-hidden="true">*</span></label>
            <input id="meeting-title" className="field" value={title} maxLength={100} placeholder={tab === "paste" ? "預設為「逐字稿 日期」" : "預設為檔名"}
              onChange={(e) => { titleTouched.current = true; setTitle(e.target.value); }} />
          </div>
          <div>
            <label htmlFor="meeting-date" className="label">日期</label>
            <input id="meeting-date" type="date" className="field" value={date} onChange={(e) => setDate(e.target.value)} required />
          </div>
          <div className="sm:col-span-2">
            <ParticipantsField value={participants} onChange={setParticipants} />
          </div>
        </div>
      </FormSection>

      </div>
      </div>

      {/* 處理選項與隱私說明平攤在下方：選項在左、隱私在右，兩者並排 */}
      <div className="grid items-start gap-x-10 gap-y-4 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
      <FormSection title="處理選項">
        <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          <label className="flex items-start gap-3">
            <input type="checkbox" className="check mt-0.5" checked={summarize} onChange={(e) => setSummarize(e.target.checked)} />
            <span className="text-[15px] font-semibold">逐字稿完成後自動產生摘要、待辦與決議
              <span className="hint mt-0.5 block font-normal">取消勾選則只產生逐字稿，之後可在結果頁按「產生摘要」。</span></span>
          </label>
          {tab !== "paste" && (
            <label className="flex items-start gap-3">
              <input type="checkbox" className="check mt-0.5" checked={keepAudio} onChange={(e) => setKeepAudio(e.target.checked)} />
              <span className="text-[15px] font-semibold">處理完成後保留音檔
                <span className="hint mt-0.5 block font-normal">取消勾選則完成後自動刪除本機音檔（處理失敗時會保留以便重試）。</span></span>
            </label>
          )}
          <div className="sm:col-span-2 empty:hidden"><Slot name="new.options" props={{ tab, extra, setExtra }} /></div>
        </div>
      </FormSection>

      <PrivacyNotice audio={tab !== "paste"} />

      </div>

      {error && <Banner tone="danger" role="alert">{error}</Banner>}

      <div className="flex flex-col-reverse items-stretch gap-3 border-t-[3px] border-ink pt-3 sm:flex-row sm:items-center sm:justify-end">
        {!hasInput && !submitting && <span className="hint sm:mr-2">{missingHint}</span>}
        <button type="submit" disabled={submitting || !hasInput} className="btn-primary sm:min-w-[7rem]">
          {submitting ? "送出中…" : "送出"}
        </button>
      </div>
    </form>
  );
}

/** 表單區塊：頂部粗墨線＋標題與說明同一行，內容緊接在下，不留左欄空白。 */
function FormSection({ title, desc, children }: { title: string; desc?: string; children: ReactNode }) {
  return (
    <section className="space-y-3 border-t-[3px] border-ink pt-2.5">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h2 className="marked font-display text-lg font-extrabold tracking-tight">{title}</h2>
        {desc && <p className="text-sm text-ink-soft">{desc}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}
