"""產生 M06 示範會議附的自編音檔 `app/demo/demo.mp3`（規格書 v1.1 §5.8：30～60 秒、團隊自編）。

這是**合成的短曲，不是語音**：沙箱與 CI 都沒有語音合成，也不可使用他人的錄音。它的用途是讓示範會議的
「音檔播放器」與「點來源跳轉並播放」有東西可以試（拖曳進度時聽得出位置）。曲子是團隊自編的 24 小節
（4/4、100 BPM、C 大調，進行 C－Am－F－G），每 4 小節重複和弦、旋律各小節不同，所以不同位置聽起來不一樣。

只用標準函式庫（wave、math、array）與 ffmpeg（專案本來就需要），不新增 Python 相依套件：

    cd backend
    python scripts/make_demo_audio.py            # 輸出 app/demo/demo.mp3
    python scripts/make_demo_audio.py --check    # 只驗證現有檔案長度（30～60 秒）

輸出是確定性的（沒有亂數）；重新產生後 mp3 的位元組可能因 ffmpeg 版本而不同，但長度一致。
"""
import argparse
import array
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

SR = 22050
BPM = 100
BEAT = 60.0 / BPM              # 0.6 秒
BAR = 4 * BEAT                 # 2.4 秒
BARS = 24                      # 57.6 秒
TAIL = 0.8                     # 淡出秒數（總長約 58.4 秒，離規格上限 60 秒留有餘裕）
OUT = Path(__file__).resolve().parents[1] / "app" / "demo" / "demo.mp3"

# MIDI 音高 → 頻率
def hz(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)

C, D, E, F, G, A, B = 60, 62, 64, 65, 67, 69, 71

# 和弦進行（每 4 小節一輪）：C、Am、F、G；低音與和弦音（以 8 度內的 MIDI 表示）
PROGRESSION = [
    (36, (C, E, G)),           # C
    (33, (C, E, A)),               # Am
    (29, (C, F, A)),           # F
    (31, (D, G, B)),           # G
]

# 旋律：每小節 8 個八分音符（0＝休止；其餘為 MIDI 音高）。24 小節各自不同，手寫、固定。
MELODY = [
    [E, 0, G, A, G, 0, E, D], [C, 0, E, G, A, 0, G, E], [A, G, E, 0, F, A, C + 12, 0], [D + 12, 0, B, G, A, 0, G, 0],
    [G, A, C + 12, 0, B, A, G, 0], [E, G, A, 0, C + 12, 0, A, G], [F, A, G, F, E, 0, D, 0], [G, 0, A, B, C + 12, 0, 0, 0],
    [C + 12, 0, B, A, G, 0, E, G], [A, 0, C + 12, A, G, 0, E, 0], [F, 0, A, C + 12, A, 0, F, 0], [D, E, G, 0, B, 0, G, 0],
    [E, 0, G, 0, C + 12, 0, B, A], [A, C + 12, 0, A, G, E, 0, D], [C, 0, F, A, G, F, E, 0], [D, 0, G, 0, B, 0, 0, 0],
    [E, G, 0, A, C + 12, 0, A, 0], [A, 0, G, E, G, 0, A, 0], [F, A, C + 12, 0, D + 12, C + 12, A, 0], [G, B, 0, D + 12, B, 0, G, 0],
    [C + 12, 0, A, G, E, 0, G, A], [E, 0, A, 0, G, E, D, 0], [F, 0, E, D, C, 0, E, 0], [C, 0, 0, 0, 0, 0, 0, 0],
]


def note(buf: array.array, start: float, dur: float, freq: float, amp: float, decay: float) -> None:
    """把一個音（基音＋二、三倍音，快速起音、指數衰減）加進緩衝區。"""
    first = int(start * SR)
    n = int(dur * SR)
    for i in range(n):
        j = first + i
        if j >= len(buf):
            break
        t = i / SR
        env = min(1.0, t / 0.012) * math.exp(-t / decay)
        w = 2 * math.pi * freq * t
        buf[j] += amp * env * (math.sin(w) + 0.30 * math.sin(2 * w) + 0.12 * math.sin(3 * w))


def render() -> array.array:
    total = int((BARS * BAR + TAIL) * SR)
    buf = array.array("f", [0.0]) * total
    for bar in range(BARS):
        t0 = bar * BAR
        bass, chord = PROGRESSION[bar % 4]
        note(buf, t0, BAR, hz(bass), 0.16, 1.4)                       # 低音：每小節一個長音
        for k, m in enumerate(chord):                                  # 和弦：每拍一次輕柔分解
            for beat in (0, 2):
                note(buf, t0 + beat * BEAT + k * 0.04, 1.2, hz(m - 12), 0.045, 0.7)
        for step, m in enumerate(MELODY[bar]):                         # 旋律：八分音符
            if m:
                note(buf, t0 + step * BEAT / 2, 0.9, hz(m), 0.13, 0.32)
    peak = max(max(buf), -min(buf)) or 1.0
    scale = 0.7 / peak
    fade_in, fade_out = int(0.05 * SR), int(TAIL * SR)
    for i in range(total):
        g = scale
        if i < fade_in:
            g *= i / fade_in
        if i >= total - fade_out:
            g *= (total - 1 - i) / fade_out
        buf[i] *= g
    return buf


def write_wav(buf: array.array, path: Path) -> None:
    pcm = array.array("h", (max(-32767, min(32767, int(x * 32767))) for x in buf))
    if sys.byteorder == "big":
        pcm.byteswap()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def probe(path: Path) -> float:
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True, check=True)
    return float(p.stdout.strip())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="只驗證現有的 demo.mp3 長度")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    if not args.check:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "demo.wav"
            write_wav(render(), wav)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-ac", "1", "-c:a", "libmp3lame",
                            "-b:a", "48k", str(args.out)], check=True)
    seconds = probe(args.out)
    print(f"{args.out}  {seconds:.2f} 秒  {args.out.stat().st_size / 1024:.0f} KB")
    if not 30 <= seconds <= 60:
        print("長度不在 30～60 秒內（規格書 §5.8）", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
