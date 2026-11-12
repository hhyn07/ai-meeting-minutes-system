"""faster-whisper：模型單例載入、轉寫、OpenCC 轉繁體、轉寫鎖。"""
import logging
import threading
from pathlib import Path
from typing import Iterable

from .. import config

log = logging.getLogger(__name__)

# 同一時間只允許 1 個轉寫任務；其餘會議維持 queued，取得鎖後才轉為 transcribing。
TRANSCRIBE_LOCK = threading.Lock()

_model = None
_model_lock = threading.Lock()
_ready = threading.Event()
_load_error: str | None = None

_converter = None
_converter_lock = threading.Lock()


def is_ready() -> bool:
    return _ready.is_set()


def load_error() -> str | None:
    return _load_error


def get_model():
    """取得（必要時載入）模型。整個程序只載入一次；載入中的呼叫會等待。"""
    global _model, _load_error
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel  # 延遲匯入，沒裝套件時其他功能仍可用

            config.models_dir().mkdir(parents=True, exist_ok=True)
            log.info("載入 faster-whisper 模型 %s（device=%s, compute=%s）",
                     config.WHISPER_MODEL, config.WHISPER_DEVICE, config.WHISPER_COMPUTE_TYPE)
            try:
                _model = WhisperModel(
                    config.WHISPER_MODEL,
                    device=config.WHISPER_DEVICE,
                    compute_type=config.WHISPER_COMPUTE_TYPE,
                    cpu_threads=config.WHISPER_CPU_THREADS,
                    download_root=str(config.models_dir()),
                )
            except Exception as e:
                _load_error = f"{type(e).__name__}: {e}"
                raise
            _load_error = None
            _ready.set()
            log.info("模型載入完成")
        return _model


def preload() -> None:
    """背景執行緒入口：預先載入模型，失敗只記錄，不影響服務。轉寫時會再試一次。"""
    try:
        get_model()
    except Exception:
        log.exception("模型預載失敗（轉寫時會再嘗試載入）")


def _get_converter():
    global _converter
    with _converter_lock:
        if _converter is None:
            from opencc import OpenCC

            _converter = OpenCC(config.OPENCC_CONFIG)
        return _converter


def to_traditional(text: str) -> str:
    return _get_converter().convert(text)


def normalize_segments(
    raw: Iterable[tuple[float, float, str]], convert=to_traditional
) -> list[dict]:
    """轉繁體、去空白、略過空字串，並修正時間戳記使其單調（start 不得小於前一段 end）。"""
    out: list[dict] = []
    prev_end = 0.0
    for start, end, text in raw:
        text = convert(text or "").strip()
        if not text:
            continue
        start = float(start)
        end = float(end)
        if start < prev_end:
            start = prev_end
        if end < start:
            end = start
        out.append({"start": round(start, 2), "end": round(end, 2), "text": text})
        prev_end = out[-1]["end"]
    return out


def transcribe(wav_path: Path) -> list[dict]:
    """轉寫 wav（呼叫端須已持有 TRANSCRIBE_LOCK）。回傳 [{start, end, text}]。"""
    model = get_model()
    segments, _info = model.transcribe(
        str(wav_path),
        language="zh",
        beam_size=5,
        vad_filter=True,
        condition_on_previous_text=False,
        initial_prompt=config.INITIAL_PROMPT,
    )
    # segments 是 generator，迭代時才真正進行轉寫
    return normalize_segments((s.start, s.end, s.text) for s in segments)
