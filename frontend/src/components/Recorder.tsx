import { useCallback, useEffect, useRef, useState } from "react";
import { fmtTs } from "../format";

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
    setElapsed(0);
    setError(null);
    setPhase("idle");
    onChange(null);
  };

  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center">
      <div className="font-mono text-4xl tabular-nums text-slate-700">{fmtTs(elapsed)}</div>
      <div className="mt-1 text-xs text-slate-400">上限 60 分鐘，滿時自動停止</div>

      <div className="mt-4 flex items-center justify-center gap-3">
        {phase === "idle" && (
          <button type="button" onClick={start} className="rounded-full bg-red-600 px-5 py-2 text-white hover:bg-red-700">
            ● 開始錄音
          </button>
        )}
        {phase === "recording" && (
          <>
            <span className="flex items-center gap-2 text-red-600">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-red-600" /> 錄音中
            </span>
            <button type="button" onClick={stop} className="rounded-full bg-slate-800 px-5 py-2 text-white hover:bg-slate-900">
              ■ 停止
            </button>
          </>
        )}
        {phase === "recorded" && (
          <button type="button" onClick={reset} className="rounded-full border border-slate-300 px-5 py-2 text-slate-700 hover:bg-slate-100">
            ↺ 重錄
          </button>
        )}
      </div>

      {phase === "recorded" && url && (
        <div className="mt-4">
          <audio controls src={url} className="mx-auto w-full max-w-md" />
          <p className="mt-1 text-xs text-slate-500">試聽確認後，按下方「送出」開始處理</p>
        </div>
      )}
      {error && <p className="mt-3 text-sm text-red-600" role="alert">{error}</p>}
    </div>
  );
}
