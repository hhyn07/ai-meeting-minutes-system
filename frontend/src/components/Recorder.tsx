import { useCallback, useEffect, useRef, useState } from "react";
import { fmtTs } from "../format";
import { IconMic, IconRefresh, IconStop } from "./icons";

const MAX_SEC = 60 * 60; // 滿 60 分鐘自動停止

type Phase = "idle" | "recording" | "recorded";

function pickMime(): string | undefined {
  if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) return undefined;
  return ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].find((t) =>
    MediaRecorder.isTypeSupported(t),
  );
}

function extOf(mime: string): string {
  if (mime.includes("mp4")) return "mp4";
  if (mime.includes("ogg")) return "ogg";
  return "webm";
}

interface Props {
  /** 錄音完成（或重錄清除）時回報檔案 */
  onChange: (file: File | null) => void;
}

export default function Recorder({ onChange }: Props) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [info, setInfo] = useState<{ size: number; sec: number } | null>(null);   // 錄音完成後的檔案資訊

  const recRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const startedAt = useRef(0);

  const clearTimer = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const stop = useCallback(() => {
    clearTimer();
    const rec = recRef.current;
    if (rec && rec.state !== "inactive") rec.stop();
  }, []);

  const releaseStream = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  // 卸載時釋放麥克風與計時器
  useEffect(
    () => () => {
      clearTimer();
      const rec = recRef.current;
      if (rec && rec.state !== "inactive") {
        rec.onstop = null;
        rec.stop();
      }
      releaseStream();
    },
    [],
  );

  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);

  const start = async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("此瀏覽器不支援錄音，請改用「上傳音檔」。（錄音需要 https 或 localhost）");
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      const name = (e as DOMException).name;
      setError(
        name === "NotAllowedError" || name === "SecurityError"
          ? "無法使用麥克風：權限被拒絕。請在瀏覽器網址列允許麥克風後再試一次。"
          : name === "NotFoundError"
            ? "找不到麥克風裝置，請確認已連接麥克風。"
            : `無法啟動錄音：${(e as Error).message}`,
      );
      return;
    }
    streamRef.current = stream;
    const mime = pickMime();
    const rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
    chunksRef.current = [];
    rec.ondataavailable = (ev) => {
      if (ev.data.size > 0) chunksRef.current.push(ev.data);
    };
    rec.onstop = () => {
      releaseStream();
      const type = rec.mimeType || mime || "audio/webm";
      const blob = new Blob(chunksRef.current, { type });
      if (blob.size === 0) {
        setError("沒有錄到任何聲音，請重試。");
        setPhase("idle");
        return;
      }
      setUrl(URL.createObjectURL(blob));
      setInfo({ size: blob.size, sec: Math.min(Math.floor((Date.now() - startedAt.current) / 1000), MAX_SEC) });
      setPhase("recorded");
      onChange(new File([blob], `recording.${extOf(type)}`, { type }));
    };
    recRef.current = rec;
    rec.start(1000);
    startedAt.current = Date.now();
    setElapsed(0);
    setPhase("recording");
    onChange(null);
    timerRef.current = window.setInterval(() => {
      const sec = Math.floor((Date.now() - startedAt.current) / 1000);
      setElapsed(Math.min(sec, MAX_SEC));
      if (sec >= MAX_SEC) stop();
    }, 250);
  };

  const reset = () => {
    setUrl(null);
    setInfo(null);
    setElapsed(0);
    setError(null);
    setPhase("idle");
    onChange(null);
  };

  const mb = info ? (info.size / 1024 / 1024).toFixed(1) : null;

  return (
    <div className="rounded-2xl border border-line-strong bg-white px-5 py-6 text-center">
      <div role="timer" aria-label="錄音時間" className="font-display text-5xl font-extrabold tabular-nums tracking-tight text-ink">{fmtTs(elapsed)}</div>

      {/* 狀態列：固定高度，錄音中／完成切換時版面不跳動 */}
      <div className="mt-2 flex h-6 items-center justify-center gap-2 text-sm">
        {phase === "idle" && <span className="text-ink-soft">準備錄音，上限 60 分鐘，滿時自動停止</span>}
        {phase === "recording" && (
          <span className="flex items-center gap-2 font-medium text-bad-text">
            <span aria-hidden="true" className="h-2 w-2 animate-softpulse rounded-full bg-bad-dot" />錄音中
          </span>
        )}
        {phase === "recorded" && <span className="font-medium text-ok-text">錄音完成</span>}
      </div>

      <div className="mt-5 flex items-center justify-center gap-3">
        {phase === "idle" && (
          <button type="button" onClick={start} className="btn-primary">
            <IconMic />開始錄音
          </button>
        )}
        {phase === "recording" && (
          <button type="button" onClick={stop} className="btn-primary">
            <IconStop className="h-3.5 w-3.5" />停止錄音
          </button>
        )}
        {phase === "recorded" && (
          <button type="button" onClick={reset} className="btn-secondary">
            <IconRefresh />重新錄音
          </button>
        )}
      </div>

      {phase === "recorded" && url && (
        <div className="mx-auto mt-6 max-w-md border-t pt-5 text-left">
          <p className="mb-2 text-[13px] text-ink-soft">
            {info && <>錄音檔　{fmtTs(info.sec)}，{mb} MB</>}
          </p>
          <audio controls src={url} className="w-full" />
          <p className="mt-2 text-xs text-ink-soft">試聽確認後，按下方「送出」開始處理</p>
        </div>
      )}
      {error && <p className="mx-auto mt-4 max-w-md rounded-md border border-bad-border bg-bad-bg px-3 py-2 text-left text-sm text-bad-text" role="alert">{error}</p>}
    </div>
  );
}
