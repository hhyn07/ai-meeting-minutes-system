"""讀取環境變數。其他模組一律以 `config.XXX` 於呼叫時讀值，方便測試覆寫。"""
import os
from pathlib import Path


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "").strip() or "gemini-2.5-flash"

WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "").strip() or "large-v3-turbo"
WHISPER_DEVICE: str = os.getenv("WHISPER_DEVICE", "").strip() or "auto"
WHISPER_COMPUTE_TYPE: str = os.getenv("WHISPER_COMPUTE_TYPE", "").strip() or "int8"
WHISPER_CPU_THREADS: int = _int("WHISPER_CPU_THREADS", 0)  # 0 = 由函式庫決定

# 簡繁轉換設定：s2twp（含臺灣慣用詞）或 s2tw（僅字形）。實作時以樣本確認後擇一。
OPENCC_CONFIG: str = os.getenv("OPENCC_CONFIG", "").strip() or "s2twp"

MAX_UPLOAD_MB: int = _int("MAX_UPLOAD_MB", 120)
MAX_DURATION_MIN: int = _int("MAX_DURATION_MIN", 60)
DATA_DIR: Path = Path(os.getenv("DATA_DIR", "").strip() or "/data")

# 上傳接受的副檔名（錄音額外接受 webm、ogg、mp4；前端檔案選擇器只開放 mp3、m4a、wav）
ALLOWED_EXTENSIONS = {".mp3", ".m4a", ".wav", ".webm", ".ogg", ".mp4"}

MAX_TITLE_LEN = 100
MAX_PARTICIPANTS = 20
INITIAL_PROMPT = "以下是繁體中文的會議逐字稿。"

NO_SPEECH_MESSAGE = "未偵測到可辨識的語音"


def audio_dir() -> Path:
    return DATA_DIR / "audio"


def tmp_dir() -> Path:
    return DATA_DIR / "tmp"


def models_dir() -> Path:
    return DATA_DIR / "models"


def db_path() -> Path:
    return DATA_DIR / "meetings.db"
