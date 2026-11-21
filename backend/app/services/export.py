"""匯出：Markdown（第 9 節格式）、逐字稿純文字與 SRT。"""
import re
from typing import Any

from ..utils import fmt_ts

EMPTY = "本次未擷取到"
UNCONFIRMED = "來源未確認"


def _cell(value: str | None) -> str:
    """表格儲存格：| 跳脫、換行改空白。"""
    s = (value or "").replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    return s.replace("|", "\\|").strip()


def source_label(item: dict[str, Any], has_timestamps: bool) -> str:
    """有時間戳記顯示 mm:ss；沒有時間戳記顯示句編號（#n，從 1 起算）；無法確認顯示「來源未確認」。"""
    idx, sec = item.get("source_idx"), item.get("source_sec")
    if has_timestamps:
        return fmt_ts(sec) if sec is not None else UNCONFIRMED
    return f"#{idx + 1}" if idx is not None else UNCONFIRMED


def _line(s: dict[str, Any], has_timestamps: bool, with_time: bool = True) -> str:
    prefix = ""
    if with_time:
        prefix = f"[{fmt_ts(s['start_sec'])}] " if has_timestamps else f"[#{s['idx'] + 1}] "
    speaker = f"{s['speaker']}：" if s.get("speaker") else ""
    return f"{prefix}{speaker}{s['text']}"


def _point_line(p: str | dict[str, Any], has_timestamps: bool) -> str:
    """重點（K6）：字串（舊形狀）或 {text, source_idx, source_sec}。有來源時在後面加（mm:ss）或（#n）；
    沒有來源就只寫文字——舊會議的重點本來就沒有來源，不標「來源未確認」（規格書 §5.4 驗收 4）。"""
    if isinstance(p, str):
        return f"- {p}"
    text = f"- {p['text']}"
    return f"{text}（{source_label(p, has_timestamps)}）" if p.get("source_idx") is not None else text


def _question_line(q: dict[str, Any], has_timestamps: bool) -> str:
    """待確認事項（M02）：一律標來源；來源無法確認時寫「來源未確認」（K5）。文字壓成單行，避免破壞版面。"""
    text = " ".join(str(q.get("text", "")).split())
    return f"- {text}（{source_label(q, has_timestamps)}）"


def build_markdown(meeting: dict[str, Any], result: dict[str, Any]) -> str:
    has_ts = meeting.get("has_timestamps", True)
    participants = "、".join(meeting["participants"]) if meeting["participants"] else "未填"
    summary = result.get("summary") or {"overview": "", "key_points": []}
    lines: list[str] = [
        f"# {meeting['title']}",
        f"- 日期：{meeting['meeting_date']}",
        f"- 參與者：{participants}",
        "",
        "## 摘要",
        summary["overview"],
        "",
        "### 重點",
    ]
    lines += [_point_line(p, has_ts) for p in summary["key_points"]] or [EMPTY]

    # 待確認事項（M02）：沒有時整個區塊不出現（舊會議的匯出內容與 M02 之前完全相同）
    questions = summary.get("open_questions") or []
    if questions:
        lines += ["", "## 待確認事項"] + [_question_line(q, has_ts) for q in questions]

    src_head = "來源時間" if has_ts else "來源句"
    lines += ["", "## 待辦事項"]
    if result["action_items"]:
        lines += [f"| 負責人 | 事項 | 期限 | {src_head} |", "|---|---|---|---|"]
        for a in result["action_items"]:
            lines.append(
                f"| {_cell(a['owner'])} | {_cell(a['task'])} | {_cell(a['due']) or '-'} "
                f"| {source_label(a, has_ts)} |"
            )
    else:
        lines.append(EMPTY)

    lines += ["", "## 決議事項"]
    if result["decisions"]:
        lines += [f"- {d['content']}（{source_label(d, has_ts)}）" for d in result["decisions"]]
    else:
        lines.append(EMPTY)

    lines += ["", "## 逐字稿"]
    # 每句之間空一行，渲染後仍各自成行
    lines.append("\n\n".join(_line(s, has_ts) for s in result["transcript"]))
    return "\n".join(lines) + "\n"


def build_transcript_txt(segments: list[dict[str, Any]], has_timestamps: bool, timestamps: bool = True) -> str:
    """逐字稿純文字。沒有可信時間戳記的會議不輸出時間（改為句編號，方便對照來源）。"""
    return "\n".join(_line(s, has_timestamps, with_time=timestamps) for s in segments) + "\n"


def _srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(segments: list[dict[str, Any]]) -> str:
    blocks = []
    for n, s in enumerate(segments, start=1):
        end = max(s["end_sec"], s["start_sec"] + 0.5)
        speaker = f"{s['speaker']}：" if s.get("speaker") else ""
        blocks.append(f"{n}\n{_srt_time(s['start_sec'])} --> {_srt_time(end)}\n{speaker}{s['text']}\n")
    return "\n".join(blocks)


def export_filename(meeting: dict[str, Any], ext: str = "md", label: str = "") -> str:
    """日期_標題[_label].ext，標題中的特殊字元換成底線。"""
    safe_title = re.sub(r"[^\w\-]+", "_", meeting["title"]).strip("_") or "meeting"
    suffix = f"_{label}" if label else ""
    return f"{meeting['meeting_date']}_{safe_title}{suffix}.{ext}"
