/** M03 Mock 模式：測試音檔（WAV）與 demo-done 的音檔標記。 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { handleMock } from "../../mock";
import { registerBaselineMocks } from "../../mock/baseline";
import { _resetMocks } from "../../mock/registry";
import { audioUrl, setAudioUrlResolver } from "./api";
import { makeToneWav, mockAudioUrl, registerAudioMock } from "./mock";

beforeEach(() => {
  _resetMocks();
  registerBaselineMocks();
  URL.createObjectURL = vi.fn(() => "blob:test-audio");
});
afterEach(() => setAudioUrlResolver(null));

describe("makeToneWav", () => {
  it("是合法的單聲道 8-bit PCM WAV，長度符合秒數", () => {
    const b = makeToneWav(2);
    const text = (o: number, n: number) => String.fromCharCode(...b.slice(o, o + n));
    const v = new DataView(b.buffer);
    expect([text(0, 4), text(8, 4), text(12, 4), text(36, 4)]).toEqual(["RIFF", "WAVE", "fmt ", "data"]);
    expect(b.length).toBe(44 + 16000);
    expect(v.getUint32(4, true)).toBe(36 + 16000);
    expect([v.getUint16(20, true), v.getUint16(22, true), v.getUint32(24, true), v.getUint16(34, true)]).toEqual([1, 1, 8000, 8]);
    expect(v.getUint32(40, true)).toBe(16000);
    expect(new Set(b.slice(44)).size).toBeGreaterThan(10);    // 不是靜音
  });
  it("極短或 0 秒仍至少有一個取樣", () => {
    expect(makeToneWav(0).length).toBe(45);
  });
});

describe("registerAudioMock", () => {
  it("demo-done 有音檔，demo-long 沒有；音檔網址換成 blob 網址（每場會議只產生一次）", async () => {
    registerAudioMock();
    expect(((await (await handleMock("/api/meetings/demo-done")).json()) as { audio_available: boolean }).audio_available).toBe(true);
    expect(((await (await handleMock("/api/meetings/demo-long")).json()) as { audio_available: boolean }).audio_available).toBe(false);
    expect(audioUrl("demo-done")).toBe("blob:test-audio");
    mockAudioUrl("demo-done");
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
  });

  it("刪除音檔後（基線的 DELETE）會議回到沒有音檔", async () => {
    registerAudioMock();
    await handleMock("/api/meetings/demo-done/audio", { method: "DELETE" });
    expect(((await (await handleMock("/api/meetings/demo-done")).json()) as { audio_available: boolean }).audio_available).toBe(false);
  });
});
