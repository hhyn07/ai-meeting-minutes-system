"""讀取環境變數。其他模組一律以 `config.XXX` 於呼叫時讀值，方便測試覆寫。"""
import os
from pathlib import Path


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _float_or_none(name: str) -> float | None:
    raw = os.getenv(name, "").strip()
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


VERSION = "0.3"


def _unit_float(name: str, default: float) -> float:
    """0～1 的小數；沒設定、不是數字或超出範圍都用預設值（避免打錯字讓合併行為悄悄變怪）。"""
    raw = os.getenv(name, "").strip()
    try:
        v = float(raw) if raw else default
    except ValueError:
        return default
    return v if 0.0 <= v <= 1.0 else default

# ---------- 開發開關 ----------
# FAKE_LLM=true：語音轉文字與摘要都不呼叫 Gemini，改回傳 app/samples/ 的固定內容，
# 不需要金鑰就能走完「音檔／逐字稿 → 逐字稿 → 摘要」。只供開發與示範（規格書 v1.1 §3.2）。
FAKE_LLM: bool = _bool("FAKE_LLM")

# DEMO_MODE=true：列表空狀態與新增頁出現「載入示範會議」，POST /api/demo 才可用（M06，規格書 §5.8）。
# 程式預設 false（正式環境不開放）；.env.example 預設 true（本機試用）。示範會議不呼叫 Gemini、不需要金鑰。
DEMO_MODE: bool = _bool("DEMO_MODE")

# ---------- Gemini（語音轉文字與摘要都走 Gemini API） ----------
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
# 摘要、待辦、決議用的模型
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
# 語音轉文字用的模型；空白表示與 GEMINI_MODEL 相同
GEMINI_STT_MODEL: str = os.getenv("GEMINI_STT_MODEL", "").strip()
# 空白＝使用模型預設值。Gemini 3 系列官方建議維持預設溫度，調低可能造成重複或品質下降。
GEMINI_TEMPERATURE: float | None = _float_or_none("GEMINI_TEMPERATURE")
GEMINI_TIMEOUT_SEC: int = _int("GEMINI_TIMEOUT_SEC", 300)

# 長音檔切成多段送出（每段完成就先顯示在畫面上）。1～30 分鐘；
# 每段以 48 kbps mp3 內嵌送出，30 分鐘約 11 MB，低於 API 單次請求 20 MB 的上限。
STT_CHUNK_MIN: int = max(1, min(30, _int("STT_CHUNK_MIN", 10)))

# 簡繁轉換安全網：Gemini 已被要求輸出繁體，這裡只處理偶發的簡體字。
# s2tw（僅字形，預設）、s2twp（含臺灣慣用詞，可能改動專有名詞）、off（關閉）
OPENCC_CONFIG: str = os.getenv("OPENCC_CONFIG", "").strip() or "s2tw"

MAX_UPLOAD_MB: int = _int("MAX_UPLOAD_MB", 120)
MAX_DURATION_MIN: int = _int("MAX_DURATION_MIN", 60)
MAX_QUEUED: int = _int("MAX_QUEUED", 20)
MAX_TRANSCRIPT_KB: int = _int("MAX_TRANSCRIPT_KB", 2048)
DATA_DIR: Path = Path(os.getenv("DATA_DIR", "").strip() or "/data")

# 上傳接受的副檔名（錄音額外接受 webm、ogg、mp4；前端檔案選擇器只開放 mp3、m4a、wav）
ALLOWED_EXTENSIONS = {".mp3", ".m4a", ".wav", ".webm", ".ogg", ".mp4"}
TRANSCRIPT_EXTENSIONS = {".txt", ".srt", ".vtt"}

# M05 重新生成合併：新項目與舊項目視為「同一項」的相似度門檻（規格書 §5.7，初始 0.6，**未經驗證，待校正**）。
# 來源句編號相差上限固定為 2（services/merge.MAX_SOURCE_GAP），不開放設定。
MERGE_SIM_THRESHOLD: float = _unit_float("MERGE_SIM_THRESHOLD", 0.6)

MAX_TITLE_LEN = 100
MAX_PARTICIPANTS = 20

NO_SPEECH_MESSAGE = "未偵測到可辨識的語音"
KEY_MISSING_MESSAGE = "未設定 GEMINI_API_KEY：請在 .env 填入金鑰並重新啟動服務，再按重試"


def stt_model() -> str:
    return GEMINI_STT_MODEL or GEMINI_MODEL


def audio_dir() -> Path:
    return DATA_DIR / "audio"


def tmp_dir() -> Path:
    return DATA_DIR / "tmp"


def db_path() -> Path:
    return DATA_DIR / "meetings.db"
