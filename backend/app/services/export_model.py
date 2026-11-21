"""匯出模型（契約 K9）：所有匯出格式的唯一資料來源。

新欄位只改這個檔（M02 已補上 open_questions 的讀取）；各匯出格式只負責呈現。
"""
from dataclasses import dataclass, field
from typing import Any

from .. import db


@dataclass
class ExportModel:
    meeting: dict[str, Any]
    transcript: list[dict[str, Any]]
    summary: dict[str, Any] | None
    action_items: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    open_questions: list[dict[str, Any]] = field(default_factory=list)   # M02：待確認事項（K6），舊會議為 []

    @property
    def has_timestamps(self) -> bool:
        return bool(self.meeting.get("has_timestamps", True))

    @property
    def key_points(self) -> list[Any]:
        return (self.summary or {}).get("key_points", [])

    @classmethod
    def load(cls, meeting: dict[str, Any]) -> "ExportModel":
        """由已通過 deps.require_meeting() 的會議建立。"""
        r = db.get_result(meeting["id"])
        return cls(meeting=meeting, transcript=r["transcript"], summary=r["summary"],
                   action_items=r["action_items"], decisions=r["decisions"],
                   open_questions=list((r["summary"] or {}).get("open_questions") or []))

    def as_result(self) -> dict[str, Any]:
        """與 db.get_result() 相同形狀，供既有的 export.build_markdown() 使用。"""
        # 待確認事項以本模型的欄位為準（K9：匯出格式只讀 ExportModel）
        summary = None if self.summary is None else {**self.summary, "open_questions": self.open_questions}
        return {"transcript": self.transcript, "summary": summary,
                "action_items": self.action_items, "decisions": self.decisions}
