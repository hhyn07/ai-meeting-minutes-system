"""Markdown 匯出（基線）。

排版程式碼仍在 services/export.py（既有測試直接呼叫 export.build_markdown），
這裡只負責把 ExportModel 轉給它，並以 register_exporter("md", …) 登記。
"""
from typing import Any

from ..services import export
from ..services.export_model import ExportModel

EXT = "md"
MEDIA_TYPE = "text/markdown; charset=utf-8"


def build(model: ExportModel, opts: dict[str, Any] | None = None) -> bytes:
    return export.build_markdown(model.meeting, model.as_result()).encode("utf-8")
