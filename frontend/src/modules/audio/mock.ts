/**
 * Mock 模式（npm run dev:mock，沒有後端）：讓 demo-done 有音檔可以播放，示範播放器與來源跳轉。
 *
 * <audio> 不經過 fetch，所以 Mock 的 fetch 攔截層管不到它。做法是在瀏覽器內產生一段測試音檔（WAV，
 * 每秒一個不同音高的短音，拖曳進度時聽得出位置），用 blob 網址當 src，並用 setAudioUrlResolver 換掉網址。
 * demo-transcribing 本來就標示有音檔（沿用共用 fixtures），所以也會用這段音檔；demo-long 與 demo-failed 保持沒有音檔。
 */
import { findMock } from "../../mock/registry";
import { setAudioUrlResolver } from "./api";

const RATE = 8000;

/** 產生單聲道 8-bit PCM WAV：第 n 秒的音高是 220 + 40n Hz，前 120 ms 為音量較大的「滴」聲標記每秒起點。 */
export function makeToneWav(seconds: number): Uint8Array {
  const n = Math.max(1, Math.round(seconds * RATE));
  const out = new Uint8Array(44 + n);
  const v = new DataView(out.buffer);
  const text = (o: number, s: string) => { for (let i = 0; i < s.length; i++) out[o + i] = s.charCodeAt(i); };
  text(0, "RIFF"); v.setUint32(4, 36 + n, true); text(8, "WAVE");
  text(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, RATE, true); v.setUint32(28, RATE, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true);
  text(36, "data"); v.setUint32(40, n, true);
  for (let i = 0; i < n; i++) {
    const sec = Math.floor(i / RATE);
    const within = (i % RATE) / RATE;
    const amp = within < 0.12 ? 0.35 : 0.08;
    out[44 + i] = Math.round(128 + 127 * amp * Math.sin(2 * Math.PI * (220 + 40 * (sec % 8)) * (i / RATE)));
  }
  return out;
}

/** 每場會議的測試音檔長度（秒）：demo-done 與它的逐字稿一樣長，其他 60 秒。 */
const SECONDS: Record<string, number> = { "demo-done": 26 };
const urls = new Map<string, string>();

export function mockAudioUrl(meetingId: string): string {
  let url = urls.get(meetingId);
  if (!url) {
    const bytes = makeToneWav(SECONDS[meetingId] ?? 60);
    url = URL.createObjectURL(new Blob([bytes.buffer as ArrayBuffer], { type: "audio/wav" }));
    urls.set(meetingId, url);
  }
  return url;
}

export function registerAudioMock(): void {
  setAudioUrlResolver(mockAudioUrl);
  // 基線的 GET /api/meetings/:id 回傳記憶體裡的會議物件本身；直接把 demo-done 標成有音檔
  const base = findMock("GET", "/api/meetings/demo-done")?.handler;
  const m = base?.({ method: "GET", path: "/api/meetings/demo-done", params: { id: "demo-done" }, query: new URLSearchParams(), body: undefined });
  if (m && typeof m === "object" && !(m instanceof Promise) && !(m instanceof Response) && "audio_available" in m) {
    (m as { audio_available: boolean }).audio_available = true;
  }
}

registerAudioMock();
