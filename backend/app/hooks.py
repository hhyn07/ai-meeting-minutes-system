"""擴充點登記處（契約 K2，規格書 v1.1 §3.4）。

新模組在 app/plugins/<模組>.py 呼叫這裡的 add_*／register_* 登記自己，不必修改任何既有檔案。

| 擴充點 | 簽章 | 呼叫時機 |
|---|---|---|
| add_meeting_view(fn) | fn(meeting: dict) -> None | GET /meetings/{id} 回應前；只能「加欄位」，唯讀、無副作用 |
| add_meeting_deleted(fn) | fn(meeting_id: str) -> None | 刪除會議後；清理模組私有資源（資料庫資料靠外鍵級聯） |
| add_postprocessor(fn, order) | fn(out: LLMOutput, ctx: Ctx) -> LLMOutput | 摘要後處理鏈，order 小的先跑。保留：100 來源、200 負責人與期限、300 去重、400 due_date |
| add_prompt_rule(fn) | fn(ctx: Ctx) -> str | None | 組提示詞時，回傳要附加的規則片語 |
| register_summarize_strategy(name, fn, when=None) | fn(segments, ctx) -> LLMOutput | 摘要；預設 single。when(ctx) 為真的策略優先（例：M19 長會議） |
| register_template(id, name, description, instruction) | — | 會議類型模板（K1 template 的驗證來源） |
| register_exporter(ext, media_type, builder) | builder(model: ExportModel, opts: dict) -> bytes | GET /meetings/{id}/export.{ext} |
| register_meeting_filter(param, fn) | fn(value: str) -> (sql_fragment, params) | GET /meetings?<param>=… 的額外篩選 |

錯誤隔離：meeting_view、meeting_deleted、postprocessor、prompt_rule、meeting_filter 的呼叫都包在
try/except 內，出錯只記錄「擴充點名稱、函式名稱、例外類型」（不含逐字稿或摘要內容，H-7）並略過，
不會拖垮主流程。摘要策略與匯出格式是該請求本身的工作，出錯照常往上拋（由管線標為失敗／回 500）。

登記是冪等的：同一個函式重複登記只算一次（create_app() 可以被呼叫多次）。
"""
import copy
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

log = logging.getLogger("app.hooks")

RESERVED_POSTPROCESS_ORDERS = {100: "來源回填（基線）", 200: "負責人與期限驗證（M01）",
                               300: "去重（M01）", 400: "due_date（M13a）"}


@dataclass
class Ctx:
    """摘要階段的上下文，傳給 prompt_rule、summarize_strategy、postprocessor。"""
    meeting: dict[str, Any]
    segments: list[dict[str, Any]]
    has_timestamps: bool = True
    participants: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    description: str
    instruction: str | None


@dataclass(frozen=True)
class Exporter:
    ext: str
    media_type: str
    builder: Callable[..., bytes]


@dataclass(frozen=True)
class Strategy:
    name: str
    fn: Callable[..., Any]
    when: Callable[[Ctx], bool] | None = None


_state: dict[str, Any] = {
    "meeting_views": [],
    "meeting_deleted": [],
    "postprocessors": {},      # order -> fn
    "prompt_rules": [],
    "strategies": {},          # name -> Strategy
    "templates": {},           # id -> Template
    "exporters": {},           # ext -> Exporter
    "meeting_filters": {},     # param -> fn
}


def snapshot() -> dict[str, Any]:
    """測試用：保存目前登記狀態。"""
    return copy.copy({k: copy.copy(v) for k, v in _state.items()})


def restore(saved: dict[str, Any]) -> None:
    """測試用：還原 snapshot() 的狀態。"""
    _state.clear()
    _state.update({k: copy.copy(v) for k, v in saved.items()})


def _name(fn: Callable) -> str:
    return f"{getattr(fn, '__module__', '?')}.{getattr(fn, '__qualname__', repr(fn))}"


def _safe(point: str, fn: Callable, *args):
    """呼叫擴充函式；出錯只記錄位置與例外類型，回傳 (成功與否, 回傳值)。"""
    try:
        return True, fn(*args)
    except Exception as e:  # noqa: BLE001 — 擴充點出錯不得拖垮主流程
        log.warning("擴充點 %s 的 %s 發生 %s，已略過", point, _name(fn), type(e).__name__)
        return False, None


def _append_once(key: str, fn: Callable) -> Callable:
    if fn not in _state[key]:
        _state[key].append(fn)
    return fn


# ---------- add_meeting_view ----------

def add_meeting_view(fn: Callable[[dict], None]) -> Callable:
    return _append_once("meeting_views", fn)


def run_meeting_views(meeting: dict[str, Any]) -> set[str]:
    """依序呼叫，回傳擴充函式新增的欄位名稱。

    擴充函式出錯時，它加到一半的欄位會被移除。規格書要求 meeting_view「唯讀」（只能加欄位）：
    若函式重新指定或刪除了既有欄位，就把既有欄位還原、它新增的欄位移除，並視為出錯略過（S0A-010）。
    只做淺層比對（不複製整份逐字稿），所以「就地修改」既有的串列或字典（例如 append 到 transcript）偵測不到。
    """
    added: set[str] = set()
    for fn in list(_state["meeting_views"]):
        before = dict(meeting)          # 淺層複本：只複製參照，不複製逐字稿內容
        ok, _ = _safe("meeting_view", fn, meeting)
        new = set(meeting) - set(before)
        changed = [k for k, v in before.items() if k not in meeting or meeting[k] is not v]
        if ok and changed:
            log.warning("擴充點 meeting_view 的 %s 修改了既有欄位 %s，已還原並略過", _name(fn), sorted(changed)[:5])
            ok = False
        if ok:
            added |= new
        else:
            for k in new:
                meeting.pop(k, None)
            meeting.update(before)
    return added


# ---------- add_meeting_deleted ----------

def add_meeting_deleted(fn: Callable[[str], None]) -> Callable:
    return _append_once("meeting_deleted", fn)


def run_meeting_deleted(meeting_id: str) -> None:
    for fn in list(_state["meeting_deleted"]):
        _safe("meeting_deleted", fn, meeting_id)


# ---------- add_postprocessor ----------

def add_postprocessor(fn: Callable, order: int) -> Callable:
    """同一個序號只能有一個函式（重複登記同一個函式不算衝突）。"""
    existing = _state["postprocessors"].get(order)
    if existing is not None and existing is not fn:
        raise ValueError(f"後處理序號 {order} 已被 {_name(existing)} 使用")
    _state["postprocessors"][order] = fn
    return fn


def run_postprocessors(out: Any, ctx: Ctx) -> Any:
    """依序號由小到大套用；某一步出錯、回傳 None 或型別不對時沿用上一步的結果。

    每一步拿到的是深層複本：就地修改到一半才出錯，也不會把改壞的內容帶到下一步。
    """
    for order in sorted(_state["postprocessors"]):
        fn = _state["postprocessors"][order]
        arg = out.model_copy(deep=True) if hasattr(out, "model_copy") else out
        ok, result = _safe(f"postprocessor[{order}]", fn, arg, ctx)
        if ok and result is not None and not isinstance(result, type(out)):
            log.warning("擴充點 postprocessor[%d] 的 %s 回傳了 %s（應為 %s），已略過",
                        order, _name(fn), type(result).__name__, type(out).__name__)
            continue
        if ok and result is not None:
            out = result
    return out


# ---------- add_prompt_rule ----------

def add_prompt_rule(fn: Callable[[Ctx], str | None]) -> Callable:
    return _append_once("prompt_rules", fn)


def collect_prompt_rules(ctx: Ctx) -> list[str]:
    rules = []
    for fn in list(_state["prompt_rules"]):
        ok, text = _safe("prompt_rule", fn, ctx)
        if ok and isinstance(text, str) and text.strip():
            rules.append(text.strip())
    return rules


# ---------- register_summarize_strategy ----------

def register_summarize_strategy(name: str, fn: Callable, when: Callable[[Ctx], bool] | None = None) -> Callable:
    _state["strategies"][name] = Strategy(name, fn, when)
    return fn


def choose_strategy(ctx: Ctx) -> Strategy:
    """有 when 且 when(ctx) 為真的策略優先（依登記順序）；否則用 single。"""
    for s in _state["strategies"].values():
        if s.when is not None:
            ok, hit = _safe(f"strategy_when[{s.name}]", s.when, ctx)
            if ok and hit:
                return s
    return _state["strategies"]["single"]


# ---------- register_template ----------

def register_template(id: str, name: str, description: str, instruction: str | None) -> Template:
    t = Template(id, name, description, instruction)
    _state["templates"][id] = t
    return t


def get_template(template_id: str) -> Template | None:
    return _state["templates"].get(template_id)


def list_templates() -> list[Template]:
    return list(_state["templates"].values())


# ---------- register_exporter ----------

def register_exporter(ext: str, media_type: str, builder: Callable[..., bytes]) -> Exporter:
    e = Exporter(ext.lower(), media_type, builder)
    _state["exporters"][e.ext] = e
    return e


def get_exporter(ext: str) -> Exporter | None:
    return _state["exporters"].get(ext.lower())


# ---------- register_meeting_filter ----------

def register_meeting_filter(param: str, fn: Callable[[str], tuple[str, list]]) -> Callable:
    _state["meeting_filters"][param] = fn
    return fn


def build_meeting_filters(query: dict[str, str]) -> list[tuple[str, list]]:
    """依查詢參數產生額外的 SQL 條件。SQL 片段由模組程式碼提供，使用者輸入只會進到參數。"""
    conds = []
    for param, fn in list(_state["meeting_filters"].items()):
        if param in query:
            ok, cond = _safe(f"meeting_filter[{param}]", fn, query[param])
            if ok and cond:
                conds.append((cond[0], list(cond[1])))
    return conds
