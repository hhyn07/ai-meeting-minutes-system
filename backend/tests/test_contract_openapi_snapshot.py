"""契約測試（規格書 v1.1 §10.2）：既有端點不得被意外改動。

快照 tests/snapshots/openapi_routes.json 由拆路由（S0-A PR 1）之前的 v0.3 產生。
之後的模組可以「新增」端點，但快照裡的每個「路徑＋方法」都必須仍然存在。
若是經過契約變更流程（§8.3）刻意移除端點，才更新快照，並在 PR 說明原因。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402

SNAPSHOT = Path(__file__).parent / "snapshots" / "openapi_routes.json"
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}


def _current_routes() -> dict[str, set[str]]:
    paths = app.openapi()["paths"]
    return {p: {m.upper() for m in ops if m in HTTP_METHODS} for p, ops in paths.items()}


def test_contract_openapi_snapshot():
    expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    current = _current_routes()
    missing = [f"{m} {p}" for p, methods in expected.items() for m in methods
               if m not in current.get(p, set())]
    assert not missing, f"既有端點消失或方法被改動：{missing}"
