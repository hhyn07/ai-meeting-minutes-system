"""契約測試 K3（規格書 v1.1 §3.4、§10.2）：模組不得繞過 deps.require_meeting() 與 scope()。

規則：
1. app/routes/ 與 app/plugins/ 內不得直接呼叫 db.get_meeting(，也不得從 db 匯入 get_meeting。
   取得會議一律用 deps.require_meeting()（app/deps.py 是唯一例外）。
2. 同樣範圍內呼叫 db.list_meetings( 必須以關鍵字傳入 owner_id（＝ deps.scope().owner_id）。
這樣 M17 登入只要改 deps.py，所有模組就自動套用擁有者限制。
"""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
SCANNED_DIRS = ("routes", "plugins")


def violations(source: str, filename: str = "<src>") -> list[str]:
    """回傳違反 K3 的位置描述（空串列＝沒有違規）。"""
    found = []
    for node in ast.walk(ast.parse(source, filename)):
        # x.get_meeting(…) 不論 x 是 db、db 的別名或 db 的子模組（meetings.get_meeting）一律算違規
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "get_meeting":
                found.append(f"{filename}:{node.lineno} 直接呼叫 db.get_meeting(，請改用 deps.require_meeting()")
            if node.func.attr == "list_meetings" and "owner_id" not in {k.arg for k in node.keywords}:
                found.append(f"{filename}:{node.lineno} db.list_meetings( 沒有傳 owner_id（deps.scope()）")
        # from ..db import get_meeting／from app.db.meetings import get_meeting 等
        if isinstance(node, ast.ImportFrom) and node.module and "db" in node.module.split("."):
            if any(a.name in ("get_meeting", "meetings") for a in node.names):
                found.append(f"{filename}:{node.lineno} 從 db 匯入 get_meeting，請改用 deps.require_meeting()")
    return found


def test_contract_access():
    files = [p for d in SCANNED_DIRS if (APP / d).is_dir() for p in sorted((APP / d).rglob("*.py"))]
    assert files, "找不到要掃描的路由檔"
    problems = [v for p in files for v in violations(p.read_text(encoding="utf-8"), str(p.relative_to(APP)))]
    assert not problems, "\n".join(problems)


def test_detector_catches_violations():
    """確認偵測器本身有效（避免規則寫錯而永遠通過）。"""
    assert violations("from .. import db\nm = db.get_meeting(x)\n")
    assert violations("from ..db import get_meeting\n")
    assert violations("from app.db.meetings import get_meeting\n")
    assert violations("db.list_meetings(limit=1, offset=0, status=None)\n")
    assert not violations("db.list_meetings(limit=1, offset=0, status=None, owner_id=s.owner_id)\n")
    assert not violations("from ..deps import require_meeting\nm = require_meeting(x)\n")
    # 別名與子模組的寫法也要抓到
    assert violations("from .. import db as d\nm = d.get_meeting(x)\n")
    assert violations("from ..db import meetings\n")
    assert violations("from ..db import meetings as dbm\nm = dbm.get_meeting(x)\n")
    assert violations("d.list_meetings(limit=1, offset=0, status=None)\n")
    # 路由函式本身叫 get_meeting 不算違規（meetings_core.get_meeting 就是端點名稱）
    assert not violations("def get_meeting(meeting_id):\n    return require_meeting(meeting_id)\n")
