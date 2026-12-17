"""用真實的 Gemini API 做冒煙測試（本專案的自動化測試一律 mock，不會呼叫 API）。

用法（在 backend/ 目錄，已設定 GEMINI_API_KEY）：
    python scripts/check_gemini.py              # 只做診斷：套件版本、模型名稱、金鑰、各用一個極短請求測試兩個模型
    python scripts/check_gemini.py audio.mp3    # 另外用真實音檔跑完整流程（切段 → 轉寫 → 摘要）
所有錯誤都會完整印在終端機（含 HTTP 狀態碼與伺服器訊息、例外堆疊）。注意：音檔會被送到 Gemini。
"""
import logging
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config  # noqa: E402
from app.services import audio, gemini, llm, stt  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def step(name: str, fn) -> bool:
    print(f"\n== {name}")
    try:
        out = fn()
        print(f"   OK  {out if out is not None else ''}")
        return True
    except Exception as e:  # noqa: BLE001 — 診斷腳本：什麼錯都要完整印出來
        print(f"   FAIL {type(e).__name__}: {e}")
        cause = e.__cause__
        if cause is not None:
            print(f"   原始例外：{type(cause).__name__} HTTP={gemini.status_code(cause)} 訊息={gemini.raw_message(cause)}")
        traceback.print_exc()
        return False


def diagnose() -> bool:
    try:
        from importlib.metadata import version
        sdk = version("google-genai")
    except Exception:  # noqa: BLE001
        sdk = "未安裝"
    print(f"google-genai 版本：{sdk}（需要 >= 2.34.0）")
    print(f"API 版本：{config.GEMINI_API_VERSION}（gemini-transcribe-1 需要 v1beta；可用 GEMINI_API_VERSION 覆寫）")
    print(f"金鑰已設定：{bool(config.GEMINI_API_KEY)}")
    print(f"摘要模型：{config.GEMINI_MODEL}")
    kind = "Interactions API（專用轉寫）" if config.is_transcribe_model(config.stt_model()) else "generate_content（JSON）"
    print(f"STT 模型：{config.stt_model()} → {kind}")
    if not config.GEMINI_API_KEY:
        print("請先設定環境變數 GEMINI_API_KEY")
        return False

    def probe_summary():
        from google.genai import types
        client = gemini.make_client(60)
        r = client.models.generate_content(model=config.GEMINI_MODEL, contents="只回覆：OK",
                                           config=types.GenerateContentConfig(**gemini.generation_kwargs()))
        return f"回應：{(r.text or '')[:30]!r}"

    def probe_stt_client():
        client = gemini.make_client(60)
        if config.is_transcribe_model(config.stt_model()) and not hasattr(client, "interactions"):
            raise RuntimeError("google-genai 太舊，沒有 client.interactions")
        return "用戶端可用"

    def probe_stt_request():
        """用 1 秒的合成音檔對 STT 模型發一個真實請求（不是只檢查套件）。沒有語音→回傳 0 句也算通過。"""
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "t.wav"
            mp3 = Path(d) / "t.mp3"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                            str(wav)], check=True)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wav), "-ar", "16000", "-ac", "1", str(mp3)],
                           check=True)
            segs = stt.transcribe_chunk(mp3, 0.0, 1.0)
        return f"請求成功，回傳 {len(segs)} 句（合成音沒有語音，0 句屬正常）"

    ok = step(f"摘要模型 {config.GEMINI_MODEL} 文字請求", probe_summary)
    ok = step("STT 用戶端能力", probe_stt_client) and ok
    ok = step(f"STT 模型 {config.stt_model()} 實際請求（1 秒合成音）", probe_stt_request) and ok
    return ok


def full_run(src: Path) -> bool:
    def run():
        with tempfile.TemporaryDirectory() as d:
            chunks = audio.encode_chunks(src, Path(d), config.STT_CHUNK_MIN * 60)
            print(f"   切成 {len(chunks)} 段")
            segs_all = []
            for i, ch in enumerate(chunks, 1):
                segs = stt.transcribe_chunk(ch.path, ch.offset, ch.duration)
                print(f"   第 {i} 段：{len(segs)} 句")
                segs_all += segs
        for s in segs_all[:8]:
            print(f"     [{s['start']:7.1f}s] {s['text']}")
        if not segs_all:
            raise RuntimeError(config.NO_SPEECH_MESSAGE)
        return segs_all

    holder = {}
    if not step("語音轉文字", lambda: holder.setdefault("segs", run()) and None):
        return False
    rows = [{"idx": i, "start_sec": s["start"], "end_sec": s["end"], "speaker": None, "text": s["text"]}
            for i, s in enumerate(holder["segs"])]

    def summarize():
        out = llm.summarize(llm.build_transcript_text(rows))
        valid = {r["idx"] for r in rows}
        for label, items in (("重點", out.key_points), ("待確認事項", out.open_questions)):
            bad = sum(1 for it in items if it.source_idx is None or it.source_idx not in valid)
            print(f"   {label}：{len(items)} 項，來源無效或缺漏 {bad} 項")
        return f"摘要：{out.overview}"

    return step("摘要", summarize)


def main() -> None:
    ok = diagnose()
    if ok and len(sys.argv) > 1:
        ok = full_run(Path(sys.argv[1]))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
