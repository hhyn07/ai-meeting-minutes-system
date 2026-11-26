"""M06 示範模式（規格書 v1.1 §5.8）：把內建的自編範例複製成一場 `done` 的會議，不呼叫 Gemini、不需要金鑰。

    app/demo/demo_meeting.json   範例內容（團隊自編，不是任何真實會議）
    app/demo/demo.mp3            可選：30～60 秒的自編合成短曲（scripts/make_demo_audio.py 產生）

流程：`load_demo()` → 讀取並容錯解析 JSON（`parse()`）→ 複製音檔 → 在單一交易內寫入會議、逐字稿、摘要、待辦、決議
（db/demo.py）。每次呼叫都是一場全新、獨立的會議（新的 id、各自一份音檔副本），所以刪除其中一場不影響其他。

**容錯**（規格：「未知欄位忽略、缺少的選用欄位用預設值，使模組未完成時仍可載入」）：
- 任何層級的未知欄位一律忽略；選用欄位缺少時用預設值（沒有摘要＝概要空白、各清單為空；沒有音檔＝以逐字稿建立）。
- 清單項目可以是字串或物件；形狀不對、文字空白的項目略過（不讓一筆壞資料讓整份示範載入失敗）。
- 唯一必要的是逐字稿：沒有任何可用的句子就丟 `DemoUnavailable`（沒有逐字稿的會議不是「示範」）。
- 沒有任何一句有時間 → 以「沒有時間戳記」的會議載入（來源以 #編號 呈現，K5）。
- 超出產品上限的內容裁到上限（重點 ≤ 7、待確認事項 ≤ 5、欄位長度同 M04），確保示範資料本身不會在使用者
  第一次編輯時被驗證擋下。

**不依賴其他模組**：不匯入 M01～M05 的任何檔案（只用 config、hooks 與自己的資料層）。哪些欄位該被示範資料涵蓋
由契約測試 tests/test_demo.py::test_contract_demo_fixture 把關。

本檔不匯入 FastAPI 或 pydantic（路由在 routes/demo.py），所以可以單獨測試。
日誌衛生（H-7）：不記錄任何逐字稿或摘要內容，只記錄例外型別與數量。
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .. import config, hooks
from ..db import demo as store

log = logging.getLogger("app.demo")

DEMO_DIR = Path(__file__).resolve().parents[1] / "demo"
DEMO_JSON = DEMO_DIR / "demo_meeting.json"
TITLE_SUFFIX = "（示範）"
DEFAULT_TITLE = "示範會議"
UNASSIGNED = "未指定"          # 與 schemas.UNASSIGNED 相同（測試會比對，避免兩邊漂移）

# 產品上限：與 M01／M02／M04 的限制一致（測試會對照 schemas、edit_rules，避免兩邊漂移）
MAX_KEY_POINTS = 7
MAX_OPEN_QUESTIONS = 5
TEXT_MAX = 500          # 重點、待辦、決議、待確認事項的文字
OWNER_MAX = 50
DUE_MAX = 50
OVERVIEW_MAX = 2000

_AUDIO_EXTS = {".mp3", ".m4a", ".wav"}
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class DemoUnavailable(Exception):
    """示範資料無法載入（檔案不存在、不是合法 JSON、沒有可用的逐字稿）。訊息不含檔案內容。"""


@dataclass(frozen=True)
class DemoData:
    title: str
    participants: list[str]
    template: str
    has_timestamps: bool
    duration_sec: float | None
    audio_name: str | None
    segments: list[dict[str, Any]]
    overview: str
    key_points: list[dict[str, Any]] = field(default_factory=list)
    open_questions: list[dict[str, Any]] = field(default_factory=list)
    action_items: list[dict[str, Any]] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)


def enabled() -> bool:
    """DEMO_MODE 開著嗎。呼叫時才讀設定（測試可以覆寫 config.DEMO_MODE）。"""
    return bool(config.DEMO_MODE)


# ---------------------------------------------------------------------------
# 容錯解析
# ---------------------------------------------------------------------------

def _line(value: Any, limit: int) -> str:
    """單行文字：非字串視為空；內部換行與 Tab 改成空白、頭尾空白去除、裁到上限。"""
    if not isinstance(value, str):
        return ""
    s = re.sub(r"\s*[\r\n\u2028\u2029]+\s*", " ", value).replace("\t", " ").strip()
    return s[:limit].rstrip()


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if f == f and f not in (float("inf"), float("-inf")) and f >= 0 else None   # 排除 NaN、無限大、負數


def _idx(value: Any, count: int) -> int | None:
    """來源句編號：必須是 0 ≤ n < 句數的整數，否則視為來源未確認（K5）。"""
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < count else None


def _items(raw: Any) -> list[Any]:
    return raw if isinstance(raw, list) else []


def _parse_segments(raw: Any) -> tuple[list[dict[str, Any]], bool]:
    """回傳 (句子, 是否有時間戳記)。句子是字串或 {text, speaker?, start?, end?}。

    時間規則：只要有任何一句有可用的 start 就視為有時間戳記；缺少 start 的句子接在前一句結束之後，
    缺少 end 的句子預設持續 2 秒，end 早於 start 時視為與 start 相同——結果一定單調不遞減。"""
    entries: list[tuple[str, str | None, float | None, float | None]] = []
    for it in _items(raw):
        if isinstance(it, str):
            text, speaker, start, end = _line(it, 2000), None, None, None
        elif isinstance(it, dict):
            text = _line(it.get("text"), 2000)
            speaker = _line(it.get("speaker"), 50) or None
            start, end = _num(it.get("start")), _num(it.get("end"))
        else:
            continue
        if text:
            entries.append((text, speaker, start, end))
    has_ts = any(e[2] is not None for e in entries)
    segments: list[dict[str, Any]] = []
    cursor = 0.0
    for text, speaker, start, end in entries:
        if has_ts:
            s = max(start if start is not None else cursor, cursor)    # 不倒退
            e = max(end if end is not None else s + 2.0, s)
            cursor = e
        else:
            s = e = 0.0
        segments.append({"start": round(s, 3), "end": round(e, 3), "speaker": speaker, "text": text})
    return segments, has_ts


def _text_list(raw: Any, key: str, limit: int, count: int) -> list[dict[str, Any]]:
    """重點、待確認事項：字串或 {text, source_idx}。"""
    out = []
    for it in _items(raw):
        if isinstance(it, str):
            text, idx = _line(it, TEXT_MAX), None
        elif isinstance(it, dict):
            text, idx = _line(it.get(key), TEXT_MAX), _idx(it.get("source_idx"), count)
        else:
            continue
        if text:
            out.append({"text": text, "source_idx": idx})
        if len(out) >= limit:
            break
    return out


def _flag(it: dict[str, Any], name: str) -> bool:
    return it.get(name) is True


def _origin(it: dict[str, Any]) -> str:
    return "manual" if it.get("origin") == "manual" else "ai"


def _action_items(raw: Any, count: int) -> list[dict[str, Any]]:
    out = []
    for it in _items(raw):
        if isinstance(it, str):
            it = {"task": it}
        if not isinstance(it, dict):
            continue
        task = _line(it.get("task"), TEXT_MAX)
        if not task:
            continue
        days = it.get("due_in_days")
        due_date = it.get("due_date")
        out.append({
            "owner": _line(it.get("owner"), OWNER_MAX) or UNASSIGNED,
            "task": task,
            "due": _line(it.get("due"), DUE_MAX) or None,
            # due_in_days 在載入時換算成 due_date；明確寫的 due_date 必須是有效的 YYYY-MM-DD，否則忽略
            "due_in_days": days if isinstance(days, int) and not isinstance(days, bool) and 0 <= days <= 3650 else None,
            "due_date": due_date if isinstance(due_date, str) and _valid_date(due_date) else None,
            "source_idx": _idx(it.get("source_idx"), count),
            "is_done": _flag(it, "is_done"), "is_new": _flag(it, "is_new"),
            "edited_by_user": _flag(it, "edited_by_user"), "origin": _origin(it),
        })
    return out


def _decisions(raw: Any, count: int) -> list[dict[str, Any]]:
    out = []
    for it in _items(raw):
        if isinstance(it, str):
            it = {"content": it}
        if not isinstance(it, dict):
            continue
        content = _line(it.get("content"), TEXT_MAX)
        if content:
            out.append({"content": content, "source_idx": _idx(it.get("source_idx"), count),
                        "is_new": _flag(it, "is_new"), "edited_by_user": _flag(it, "edited_by_user"),
                        "origin": _origin(it)})
    return out


def _valid_date(value: str) -> bool:
    if not _DATE.fullmatch(value):          # [0-9]：\d 會比對全形數字
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _title(raw: Any) -> str:
    base = _line(raw, config.MAX_TITLE_LEN) or DEFAULT_TITLE
    if base.endswith(TITLE_SUFFIX):
        base = base[: -len(TITLE_SUFFIX)].rstrip() or DEFAULT_TITLE
    return base[: config.MAX_TITLE_LEN - len(TITLE_SUFFIX)].rstrip() + TITLE_SUFFIX


def parse(raw: Any) -> DemoData:
    """把 JSON 解析結果整理成固定形狀（容錯規則見模組說明）。沒有可用的逐字稿丟 DemoUnavailable。"""
    if not isinstance(raw, dict):
        raise DemoUnavailable("示範資料的格式不正確（最外層必須是物件）")
    segments, has_ts = _parse_segments(raw.get("transcript"))
    if not segments:
        raise DemoUnavailable("示範資料沒有可用的逐字稿")
    n = len(segments)
    summary = raw.get("summary") if isinstance(raw.get("summary"), dict) else {}
    participants = [p for p in (_line(x, 50) for x in _items(raw.get("participants"))) if p][: config.MAX_PARTICIPANTS]
    template = raw.get("template") if isinstance(raw.get("template"), str) else "general"
    if hooks.get_template(template) is None:
        template = "general"
    audio = raw.get("audio")
    declared = _num(raw.get("duration_sec"))
    return DemoData(
        title=_title(raw.get("title")), participants=participants, template=template, has_timestamps=has_ts,
        duration_sec=declared if declared is not None else (segments[-1]["end"] if has_ts else None),
        audio_name=audio if isinstance(audio, str) and audio else None,
        segments=segments, overview=_line(summary.get("overview"), OVERVIEW_MAX),
        key_points=_text_list(summary.get("key_points"), "text", MAX_KEY_POINTS, n),
        open_questions=_text_list(summary.get("open_questions"), "text", MAX_OPEN_QUESTIONS, n),
        action_items=_action_items(summary.get("action_items"), n),
        decisions=_decisions(summary.get("decisions"), n),
    )


def read_data(path: Path | None = None) -> DemoData:
    """讀取並解析示範資料。檔案不存在或不是合法 JSON → DemoUnavailable。"""
    path = DEMO_JSON if path is None else path
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise DemoUnavailable("找不到示範資料檔案") from e
    except ValueError as e:                      # JSONDecodeError、UnicodeDecodeError 都是 ValueError
        raise DemoUnavailable("示範資料不是合法的 JSON") from e
    return parse(raw)


# ---------------------------------------------------------------------------
# 載入
# ---------------------------------------------------------------------------

def _audio_source(name: str | None, base: Path) -> Path | None:
    """音檔必須是示範資料夾內的單一檔名（不接受路徑，避免 `../` 讀到別的檔案）；找不到就沒有音檔。"""
    if not isinstance(name, str) or not name or name != Path(name).name or Path(name).suffix.lower() not in _AUDIO_EXTS:
        return None
    path = base / name
    return path if path.is_file() else None


def _copy_audio(src: Path, meeting_id: str) -> Path:
    """複製到音檔資料夾（每場會議一份：刪除會議時音檔跟著刪，不影響其他場）。
    先寫暫存檔再 rename，避免留下半份檔案被串流出去。"""
    dest_dir = config.audio_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{meeting_id}{src.suffix.lower()}"
    part = dest.with_name(dest.name + ".part")
    try:
        shutil.copyfile(src, part)
        os.replace(part, dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return dest


def load_demo(*, owner_id: int | None = None, today: date | None = None, data: DemoData | None = None,
              demo_dir: Path | None = None) -> str:
    """載入一場新的示範會議，回傳會議 id。每次呼叫都是全新的一場（新 id、各自的音檔副本）。

    owner_id：資料範圍（K3）。路由傳 `deps.scope().owner_id`，登入（M17）啟用後示範會議就屬於載入的人。
    today：會議日期（預設今天）；待辦的 due_in_days 以它換算 due_date。
    data、demo_dir：測試用，換掉內建資料與音檔所在資料夾。
    音檔複製失敗（磁碟滿、權限）時照樣載入，只是沒有音檔（容錯）；寫入資料庫失敗則刪除已複製的音檔並把例外往上拋。
    """
    d = read_data() if data is None else data
    meeting_date = today or date.today()
    meeting_id = str(uuid.uuid4())

    audio_path = ""
    src = _audio_source(d.audio_name, DEMO_DIR if demo_dir is None else demo_dir)
    if src is not None:
        try:
            audio_path = str(_copy_audio(src, meeting_id))
        except OSError as e:
            log.warning("示範音檔複製失敗（%s），改為沒有音檔的示範會議", type(e).__name__)

    actions = [{**a, "due_date": (meeting_date + timedelta(days=a["due_in_days"])).isoformat()
                if a["due_in_days"] is not None else a["due_date"]} for a in d.action_items]
    try:
        store.insert_demo_meeting(
            id=meeting_id, title=d.title, meeting_date=meeting_date.isoformat(), participants=d.participants,
            audio_path=audio_path, duration_sec=d.duration_sec, has_timestamps=d.has_timestamps,
            template=d.template, owner_id=owner_id, segments=d.segments, overview=d.overview,
            key_points=d.key_points, open_questions=d.open_questions, action_items=actions, decisions=d.decisions)
    except BaseException:
        if audio_path:
            Path(audio_path).unlink(missing_ok=True)
        raise
    log.info("已載入示範會議（%d 句、%d 待辦、%s）", len(d.segments), len(d.action_items),
             "含音檔" if audio_path else "沒有音檔")
    return meeting_id
