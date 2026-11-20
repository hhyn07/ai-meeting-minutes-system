"""待辦（action_items）的單項操作。"""
from typing import Any

from .core import _src, connect


def set_action_done(meeting_id: str, item_id: int, done: bool) -> dict[str, Any] | None:
    with connect() as c:
        cur = c.execute("UPDATE action_items SET is_done=? WHERE id=? AND meeting_id=?",
                        (int(done), item_id, meeting_id))
        if cur.rowcount == 0:
            return None
        row = c.execute(
            "SELECT id, owner, task, due, is_done, source_sec, source_idx FROM action_items WHERE id=?",
            (item_id,)).fetchone()
    return _src(row) | {"is_done": bool(row["is_done"])}
