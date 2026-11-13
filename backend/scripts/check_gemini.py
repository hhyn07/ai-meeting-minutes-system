"""用真實的 Gemini API 做冒煙測試（本專案的自動化測試一律 mock，不會呼叫 API）。

用法（在 backend/ 目錄，已設定 GEMINI_API_KEY）：
    python scripts/check_gemini.py path/to/short_audio.mp3
會印出：切段數、每段轉寫出的句數與前幾句（含時間），最後再跑一次摘要。
注意：會把這個音檔送到 Gemini。
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402
from app.services import audio, llm, stt  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if not config.GEMINI_API_KEY:
        sys.exit("請先設定環境變數 GEMINI_API_KEY")
    src = Path(sys.argv[1])
    print(f"STT 模型：{config.stt_model()}　摘要模型：{config.GEMINI_MODEL}")
    with tempfile.TemporaryDirectory() as d:
        chunks = audio.encode_chunks(src, Path(d), config.STT_CHUNK_MIN * 60)
        print(f"切成 {len(chunks)} 段")
        all_segs = []
        for i, ch in enumerate(chunks, 1):
            segs = stt.transcribe_chunk(ch.path, ch.offset, ch.duration)
            print(f"第 {i} 段：{len(segs)} 句")
            all_segs += segs
    for s in all_segs[:8]:
        print(f"  [{s['start']:7.1f}s] {s['text']}")
    rows = [{"idx": i, "start_sec": s["start"], "end_sec": s["end"], "speaker": None, "text": s["text"]}
            for i, s in enumerate(all_segs)]
    out = llm.summarize(llm.build_transcript_text(rows))
    print("摘要：", out.overview)


if __name__ == "__main__":
    main()
