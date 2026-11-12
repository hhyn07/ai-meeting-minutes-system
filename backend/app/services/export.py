"""Markdown 匯出（第 9 節格式）。"""
import re
from typing import Any

from ..utils import fmt_ts

EMPTY = "本次未擷取到"


def _cell(value: str | None) -> str:
    """表格儲存格：| 跳脫、換行改空白。"""
    s = (value or "").replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    return s.replace("|", "\\|").strip()


def build_markdown(meeting: dict[str, Any], result: dict[str, Any]) -> str:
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
    lines += [f"- {p}" for p in summary["key_points"]] or [EMPTY]

    lines += ["", "## 待辦事項"]
    if result["action_items"]:
        lines += ["| 負責人 | 事項 | 期限 | 來源時間 |", "|---|---|---|---|"]
        for a in result["action_items"]:
            lines.append(
                f"| {_cell(a['owner'])} | {_cell(a['task'])} | {_cell(a['due']) or '-'} "
                f"| {fmt_ts(a['source_sec'])} |"
            )
    else:
        lines.append(EMPTY)

    lines += ["", "## 決議事項"]
    if result["decisions"]:
        lines += [f"- {d['content']}（{fmt_ts(d['source_sec'])}）" for d in result["decisions"]]
    else:
        lines.append(EMPTY)

    lines += ["", "## 逐字稿"]
    # 每句之間空一行，渲染後仍各自成行
    lines.append("\n\n".join(f"[{fmt_ts(s['start_sec'])}] {s['text']}" for s in result["transcript"]))
    return "\n".join(lines) + "\n"


def export_filename(meeting: dict[str, Any]) -> str:
    """日期_標題.md，標題中的特殊字元換成底線。"""
    safe_title = re.sub(r"[^\w\-]+", "_", meeting["title"]).strip("_") or "meeting"
    return f"{meeting['meeting_date']}_{safe_title}.md"
