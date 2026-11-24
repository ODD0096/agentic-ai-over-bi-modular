"""Per-organisation AI cost limits: accounting, daily budgets and concurrency caps for every model call.

Every chat client is built in ``auto_ontology.utils.llm_invoke._build_client`` and carries the ``GATE`` callback below,
so every model call -- the safe_* wrappers and the agents' direct ``llm.invoke`` alike -- passes through it:

* before the call: the organisation's daily budget is checked (``check``) and a slot is taken from the organisation's
  concurrency cap and then from the process-wide cap, each with a bounded wait;
* after the call (answer or error): the slots are given back and the call is counted in ``ai_usage`` with the tokens
  the provider reported, or an estimate from the characters sent and received when it reported none.

Which organisation a call belongs to comes from a context variable the caller sets::

    with ai_budget.for_tenant(tenant.tenant_id, "tile_analysis"):
        ...  # every model call in here is counted and limited for this organisation

A call made outside such a block is counted under ``unattributed`` and limited by its own (global) budget.

Interactive chat has its own, higher allowance (``AI_CHAT_DAILY_*``); everything else -- tile analysis, refresh,
decks, suggestions, other -- shares the background allowance (``AI_TENANT_DAILY_*``). Both can be overridden per
organisation in ``ai_budget``. Over the limit, the call is refused with ``AIBudgetExceeded`` (HTTP 429 through
``install``); no free slot within the wait gives ``AIBusy`` (HTTP 503). Both carry a message fit to show a person.

The concurrency caps are per process (each API process and each chat worker process has its own); the budgets are
shared through Postgres. When the accounting database cannot be reached, calls are allowed (and logged): the caps
still hold, and an outage of the store must not take every AI feature down with it.
"""

from __future__ import annotations

import contextlib
import contextvars
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.callbacks import BaseCallbackHandler

from auto_ontology.utils.llm_invoke import LLMGateError

logger = logging.getLogger(__name__)

FEATURES = ("chat", "tile_analysis", "refresh", "deck", "suggestions", "work", "other")
INTERACTIVE = frozenset({"chat"})
UNATTRIBUTED = "unattributed"

BUDGET_MESSAGE = "Your organisation reached today's AI limit; it resets at 00:00 UTC."
BUSY_MESSAGE = "The AI service is busy right now; please try again in a minute."


# ----------------------------------------------------------------------------------------------- settings


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except ValueError:
        return default


def enabled() -> bool:
    return os.environ.get("AI_BUDGET_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")


def default_limits(tenant_id: str) -> dict[str, int]:
    """The limits from the environment (0 or less means unlimited)."""
    if tenant_id == UNATTRIBUTED:
        calls = _env_int("AI_UNATTRIBUTED_DAILY_CALLS", 2000)
        tokens = _env_int("AI_UNATTRIBUTED_DAILY_TOKENS", 20_000_000)
        return {"daily_calls": calls, "daily_tokens": tokens, "chat_daily_calls": calls, "chat_daily_tokens": tokens,
                "max_inflight": _env_int("AI_UNATTRIBUTED_MAX_INFLIGHT", 0)}
    return {
        "daily_calls": _env_int("AI_TENANT_DAILY_CALLS", 300),
        "daily_tokens": _env_int("AI_TENANT_DAILY_TOKENS", 3_000_000),
        "chat_daily_calls": _env_int("AI_CHAT_DAILY_CALLS", 1000),
        "chat_daily_tokens": _env_int("AI_CHAT_DAILY_TOKENS", 10_000_000),
        "max_inflight": _env_int("AI_TENANT_MAX_INFLIGHT", 3),
    }


def global_max_inflight() -> int:
    return _env_int("LLM_MAX_INFLIGHT", 6)


def wait_seconds(feature: str) -> float:
    if feature in INTERACTIVE:
        return _env_float("AI_INFLIGHT_WAIT_S", 30.0)
    return _env_float("AI_BACKGROUND_INFLIGHT_WAIT_S", 180.0)


def _cost(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens / 1000.0) * _env_float("AI_COST_PER_1K_INPUT", 0.005) + (
        output_tokens / 1000.0) * _env_float("AI_COST_PER_1K_OUTPUT", 0.025)


# ----------------------------------------------------------------------------------------------- errors


class AIGateError(LLMGateError):
    """A model call refused before it was sent. ``str()`` is the message to show; ``status_code`` the HTTP status."""

    status_code = 503

    def __init__(self, message: str, *, tenant_id: str = "", feature: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.tenant_id = tenant_id
        self.feature = feature


class AIBudgetExceeded(AIGateError):
    status_code = 429

    def __init__(self, tenant_id: str = "", feature: str = "", *, limit: str = "") -> None:
        super().__init__(BUDGET_MESSAGE, tenant_id=tenant_id, feature=feature)
        self.limit = limit


class AIBusy(AIGateError):
    status_code = 503

    def __init__(self, tenant_id: str = "", feature: str = "") -> None:
        super().__init__(BUSY_MESSAGE, tenant_id=tenant_id, feature=feature)


class AIStopped(AIGateError):
    """The organisation's administrator stopped this agent or all AI (Admin → AI governance; ai_governance/hub.py)."""

    status_code = 503


def http_error(exc: AIGateError) -> HTTPException:
    """The friendly HTTP error for a refused call (429 over budget, 503 busy)."""
    return HTTPException(exc.status_code, exc.message)


# ----------------------------------------------------------------------------------------------- context

_CTX: contextvars.ContextVar[tuple[str, str] | None] = contextvars.ContextVar("ai_budget_tenant", default=None)


def _feature(feature: str | None) -> str:
    return feature if feature in FEATURES else "other"


@contextlib.contextmanager
def for_tenant(tenant_id: str | None, feature: str | None = "other", *, agent: str | None = None,
               subject: tuple[str, str] | str | None = None) -> Iterator[None]:
    """Count and limit every model call in the block for *tenant_id*, tagged with *feature*.

    *feature* None keeps the feature of an enclosing block of the same organisation (e.g. a refresh that writes tile
    analyses stays "refresh"), else "other". *agent* names the registered agent making the calls and *subject* what it
    acts on (``("work_item", id)``); both are recorded with every run (``agents_registry``).
    """
    outer = _CTX.get()
    tid = (tenant_id or "").strip() or UNATTRIBUTED
    if feature is None:
        feat = outer[1] if outer and outer[0] == tid else "other"
    else:
        feat = _feature(feature)
    token = _CTX.set((tid, feat))
    try:
        if agent or subject:
            from auto_ontology.server import agents_registry  # noqa: PLC0415

            with agents_registry.acting(agent, subject):
                yield
        else:
            yield
    finally:
        _CTX.reset(token)


def feature_for(tenant_id: str, default: str) -> str:
    """The enclosing block's feature when it is for *tenant_id*, else *default*."""
    outer = _CTX.get()
    return outer[1] if outer and outer[0] == tenant_id else _feature(default)


def current() -> tuple[str, str]:
    """(tenant_id, feature) of the calls made here; ``unattributed`` outside a ``for_tenant`` block."""
    return _CTX.get() or (UNATTRIBUTED, "other")


def tenant_for_database(database: str | None) -> str | None:
    """The organisation whose warehouse or source-system database is *database* (the chat worker and the ingestion
    service know the database, not the organisation)."""
    if not database:
        return None
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415

        for t in tenancy.all_tenants():
            if str(database).casefold() in {str(d).casefold() for d in t.databases()} or t.tenant_id == database:
                return t.tenant_id
    except Exception:  # noqa: BLE001 — counted as unattributed
        logger.warning("ai_budget: no organisation found for database %r", database, exc_info=True)
    return None


# ----------------------------------------------------------------------------------------------- store

DDL = """
CREATE TABLE IF NOT EXISTS ai_usage (
    tenant_id text NOT NULL,
    day date NOT NULL,
    feature text NOT NULL,
    calls integer NOT NULL DEFAULT 0,
    failed_calls integer NOT NULL DEFAULT 0,
    input_tokens bigint NOT NULL DEFAULT 0,
    output_tokens bigint NOT NULL DEFAULT 0,
    estimated_calls integer NOT NULL DEFAULT 0,
    est_cost numeric(14, 6) NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, day, feature)
);
CREATE TABLE IF NOT EXISTS ai_budget (
    tenant_id text PRIMARY KEY,
    daily_calls integer,
    daily_tokens bigint,
    chat_daily_calls integer,
    chat_daily_tokens bigint,
    max_inflight integer,
    updated_by text,
    updated_at timestamptz NOT NULL DEFAULT now()
);
-- a temporary lift of the daily limits (the owner, 19 Nov 2026: "revoke the AI limits per organisation for the next 2
-- days"): until this moment the organisation's daily call and token limits do not apply; concurrency still does
ALTER TABLE ai_budget ADD COLUMN IF NOT EXISTS unlimited_until timestamptz;
"""


class PgStore:
    """``ai_usage`` and ``ai_budget`` in the platform store."""

    def __init__(self) -> None:
        self._ready = False
        self._lock = threading.Lock()

    def _conn(self):  # noqa: ANN202
        import psycopg  # noqa: PLC0415
        from psycopg.rows import dict_row  # noqa: PLC0415

        from auto_ontology.server import tenancy  # noqa: PLC0415

        return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row, connect_timeout=5)

    def ensure(self) -> None:
        if self._ready:
            return
        with self._lock:
            if not self._ready:
                with self._conn() as c:
                    c.execute(DDL)
                self._ready = True

    def usage(self, tenant_id: str, day: date, interactive: bool) -> tuple[int, int]:
        self.ensure()
        with self._conn() as c:
            r = c.execute(
                "SELECT COALESCE(SUM(calls),0) AS calls, COALESCE(SUM(input_tokens+output_tokens),0) AS tokens "
                "FROM ai_usage WHERE tenant_id=%s AND day=%s AND (feature = ANY(%s)) = %s",
                (tenant_id, day, list(INTERACTIVE), interactive)).fetchone()
        return int(r["calls"]), int(r["tokens"])

    def record(self, tenant_id: str, day: date, feature: str, *, input_tokens: int, output_tokens: int,
               estimated: bool, failed: bool, cost: float) -> None:
        self.ensure()
        with self._conn() as c:
            c.execute(
                """INSERT INTO ai_usage (tenant_id, day, feature, calls, failed_calls, input_tokens, output_tokens,
                                         estimated_calls, est_cost)
                   VALUES (%s,%s,%s,1,%s,%s,%s,%s,%s)
                   ON CONFLICT (tenant_id, day, feature) DO UPDATE SET
                     calls = ai_usage.calls + 1,
                     failed_calls = ai_usage.failed_calls + EXCLUDED.failed_calls,
                     input_tokens = ai_usage.input_tokens + EXCLUDED.input_tokens,
                     output_tokens = ai_usage.output_tokens + EXCLUDED.output_tokens,
                     estimated_calls = ai_usage.estimated_calls + EXCLUDED.estimated_calls,
                     est_cost = ai_usage.est_cost + EXCLUDED.est_cost,
                     updated_at = now()""",
                (tenant_id, day, feature, int(failed), input_tokens, output_tokens, int(estimated), cost))

    def overrides(self, tenant_id: str) -> dict[str, Any]:
        self.ensure()
        with self._conn() as c:
            r = c.execute("SELECT daily_calls, daily_tokens, chat_daily_calls, chat_daily_tokens, max_inflight, "
                          "unlimited_until > now() AS lifted FROM ai_budget WHERE tenant_id=%s", (tenant_id,)).fetchone()
        out = {k: v for k, v in (r or {}).items() if v is not None and k != "lifted"}
        if r and r.get("lifted"):
            # 0 means unlimited: the daily limits are lifted until unlimited_until; max_inflight stays
            out.update(daily_calls=0, daily_tokens=0, chat_daily_calls=0, chat_daily_tokens=0)
        return out

    def report(self, tenant_id: str, since: date) -> list[dict[str, Any]]:
        self.ensure()
        with self._conn() as c:
            return c.execute(
                "SELECT day, feature, calls, failed_calls, input_tokens, output_tokens, estimated_calls, "
                "est_cost::float AS est_cost FROM ai_usage WHERE tenant_id=%s AND day >= %s ORDER BY day, feature",
                (tenant_id, since)).fetchall()


STORE: Any = PgStore()

_LIMIT_TTL = 30.0
_limit_cache: dict[str, tuple[float, dict[str, int]]] = {}
_limit_lock = threading.Lock()
_last_store_warning = 0.0


def _warn_store(what: str) -> None:
    global _last_store_warning
    now = time.monotonic()
    if now - _last_store_warning > 60:
        _last_store_warning = now
        logger.warning("ai_budget: the usage store failed (%s); allowing the call", what, exc_info=True)


def limits(tenant_id: str) -> dict[str, int]:
    """The organisation's limits: the environment's defaults with its ``ai_budget`` row over them (cached 30 s)."""
    now = time.monotonic()
    with _limit_lock:
        hit = _limit_cache.get(tenant_id)
        if hit and now - hit[0] < _LIMIT_TTL:
            return hit[1]
    out = default_limits(tenant_id)
    try:
        out.update({k: int(v) for k, v in STORE.overrides(tenant_id).items()})
    except Exception:  # noqa: BLE001
        _warn_store("limits")
    with _limit_lock:
        _limit_cache[tenant_id] = (now, out)
    return out


def _today() -> date:
    return datetime.now(timezone.utc).date()


def check(tenant_id: str | None = None, feature: str | None = None) -> None:
    """Refuse a call that would go over the organisation's budget for today (``AIBudgetExceeded``)."""
    if not enabled():
        return
    ctx_tenant, ctx_feature = current()
    tid = tenant_id or ctx_tenant
    feat = _feature(feature or ctx_feature)
    interactive = feat in INTERACTIVE
    lim = limits(tid)
    max_calls = lim["chat_daily_calls"] if interactive else lim["daily_calls"]
    max_tokens = lim["chat_daily_tokens"] if interactive else lim["daily_tokens"]
    if max_calls <= 0 and max_tokens <= 0:
        return
    try:
        calls, tokens = STORE.usage(tid, _today(), interactive)
    except Exception:  # noqa: BLE001
        _warn_store("usage")
        return
    if max_calls > 0 and calls >= max_calls:
        raise AIBudgetExceeded(tid, feat, limit="calls")
    if max_tokens > 0 and tokens >= max_tokens:
        raise AIBudgetExceeded(tid, feat, limit="tokens")


def record(tenant_id: str, feature: str, *, input_tokens: int, output_tokens: int, estimated: bool,
           failed: bool = False) -> None:
    """Count one model call (never raises)."""
    try:
        STORE.record(tenant_id, _today(), _feature(feature), input_tokens=max(0, int(input_tokens)),
                     output_tokens=max(0, int(output_tokens)), estimated=estimated, failed=failed,
                     cost=_cost(input_tokens, output_tokens))
    except Exception:  # noqa: BLE001
        _warn_store("record")


# ----------------------------------------------------------------------------------------------- concurrency

_sem_lock = threading.Lock()
_global_sem: tuple[int, threading.BoundedSemaphore] | None = None
_tenant_sems: dict[str, tuple[int, threading.BoundedSemaphore]] = {}
_inflight: dict[str, int] = {}


def _global() -> threading.BoundedSemaphore | None:
    global _global_sem
    size = global_max_inflight()
    if size <= 0:
        return None
    with _sem_lock:
        if _global_sem is None or _global_sem[0] != size:
            _global_sem = (size, threading.BoundedSemaphore(size))
        return _global_sem[1]


def _tenant(tenant_id: str) -> threading.BoundedSemaphore | None:
    size = int(limits(tenant_id).get("max_inflight") or 0)
    if size <= 0:
        return None
    with _sem_lock:
        hit = _tenant_sems.get(tenant_id)
        if hit is None or hit[0] != size:
            hit = (size, threading.BoundedSemaphore(size))
            _tenant_sems[tenant_id] = hit
        return hit[1]


def acquire(tenant_id: str, feature: str) -> list[threading.BoundedSemaphore]:
    """Take a slot from the organisation's cap, then from the process-wide one; ``AIBusy`` after the bounded wait."""
    deadline = time.monotonic() + max(0.0, wait_seconds(feature))
    held: list[threading.BoundedSemaphore] = []
    for sem in (_tenant(tenant_id), _global()):
        if sem is None:
            continue
        if not sem.acquire(timeout=max(0.0, deadline - time.monotonic())):
            release(held)
            raise AIBusy(tenant_id, feature)
        held.append(sem)
    with _sem_lock:
        _inflight[tenant_id] = _inflight.get(tenant_id, 0) + 1
    return held


def release(held: list[threading.BoundedSemaphore], tenant_id: str | None = None) -> None:
    for sem in reversed(held):
        try:
            sem.release()
        except ValueError:  # a semaphore replaced after a size change: nothing to give back
            pass
    if tenant_id is not None:
        with _sem_lock:
            if _inflight.get(tenant_id):
                _inflight[tenant_id] -= 1


@contextlib.contextmanager
def slot(tenant_id: str | None = None, feature: str | None = None) -> Iterator[None]:
    """Budget check and slots around a block (for model calls that do not go through a langchain client)."""
    ctx_tenant, ctx_feature = current()
    tid, feat = tenant_id or ctx_tenant, _feature(feature or ctx_feature)
    if not enabled():
        yield
        return
    check(tid, feat)
    held = acquire(tid, feat)
    try:
        yield
    finally:
        release(held, tid)


def in_flight() -> dict[str, int]:
    with _sem_lock:
        return {k: v for k, v in _inflight.items() if v}


def _reset_for_tests() -> None:
    global _global_sem
    with _sem_lock:
        _global_sem = None
        _tenant_sems.clear()
        _inflight.clear()
    with _limit_lock:
        _limit_cache.clear()
    GATE._runs.clear()


# ----------------------------------------------------------------------------------------------- the callback


def _chars(obj: Any) -> int:
    if obj is None:
        return 0
    if isinstance(obj, str):
        return len(obj)
    if isinstance(obj, (list, tuple)):
        return sum(_chars(x) for x in obj)
    content = getattr(obj, "content", None)
    n = _chars(content) if content is not None else 0
    tool_calls = getattr(obj, "tool_calls", None) or (getattr(obj, "additional_kwargs", None) or {}).get("tool_calls")
    if tool_calls:
        n += len(str(tool_calls))
    if isinstance(obj, dict):
        n += _chars(obj.get("text")) + _chars(obj.get("content"))
    return n


def _estimate(chars: int) -> int:
    return (chars + 3) // 4


def usage_of(response: Any) -> tuple[int, int] | None:
    """(input, output) tokens as the provider reported them, or None."""
    out = getattr(response, "llm_output", None) or {}
    tu = out.get("token_usage") or out.get("usage") or {}
    if isinstance(tu, dict) and (tu.get("prompt_tokens") or tu.get("completion_tokens")):
        return int(tu.get("prompt_tokens") or 0), int(tu.get("completion_tokens") or 0)
    i = o = 0
    found = False
    for gens in getattr(response, "generations", None) or []:
        for g in gens:
            um = getattr(getattr(g, "message", None), "usage_metadata", None)
            if um:
                found = True
                i += int(um.get("input_tokens") or 0)
                o += int(um.get("output_tokens") or 0)
    return (i, o) if found else None


def _output_chars(response: Any) -> int:
    n = 0
    for gens in getattr(response, "generations", None) or []:
        for g in gens:
            msg = getattr(g, "message", None)
            n += _chars(msg) if msg is not None else _chars(getattr(g, "text", ""))
    return n


@dataclass
class _Run:
    tenant_id: str
    feature: str
    held: list[threading.BoundedSemaphore]
    input_chars: int
    agent: Any = None  # agents_registry.RunCtx: which agent, on what, for whom
    model: str | None = None
    started: float = field(default_factory=time.monotonic)


class AIGate(BaseCallbackHandler):
    """Budget check and slots before each model call, release and accounting after it.

    ``raise_error`` makes langchain let the refusal through to the caller instead of logging it away.
    """

    raise_error = True

    def __init__(self) -> None:
        super().__init__()
        self._runs: dict[uuid.UUID, _Run] = {}
        self._lock = threading.Lock()

    def _reap(self) -> None:
        """Give back the slots of runs whose end never came (a guard; langchain always ends a started run)."""
        horizon = time.monotonic() - 4 * _env_float("LLM_INVOKE_TIMEOUT_S", 120.0) - 60
        with self._lock:
            stale = [k for k, r in self._runs.items() if r.started < horizon]
            runs = [self._runs.pop(k) for k in stale]
        for r in runs:
            release(r.held, r.tenant_id)

    def _start(self, run_id: uuid.UUID, input_chars: int, kwargs: dict[str, Any]) -> None:
        from auto_ontology.server import agents_registry  # noqa: PLC0415

        agent = agents_registry.current()
        params = kwargs.get("invocation_params") or {}
        model = params.get("model") or params.get("model_name")
        tenant_id, feature = current()
        # the kill switches (Admin → AI governance): always enforced, budget or not, before anything is sent
        from auto_ontology.server.ai_governance import hub  # noqa: PLC0415

        why = hub.stopped(tenant_id, getattr(agent, "agent", None))
        if why:
            raise AIStopped(why, tenant_id=tenant_id, feature=feature)
        held: list[threading.BoundedSemaphore] = []
        if enabled():
            self._reap()
            check(tenant_id, feature)
            held = acquire(tenant_id, feature)
        with self._lock:
            self._runs[run_id] = _Run(tenant_id, feature, held, input_chars, agent, model)

    def on_chat_model_start(self, serialized: Any, messages: Any, *, run_id: uuid.UUID, **kwargs: Any) -> None:
        self._start(run_id, _chars(messages), kwargs)

    def on_llm_start(self, serialized: Any, prompts: Any, *, run_id: uuid.UUID, **kwargs: Any) -> None:
        self._start(run_id, _chars(prompts), kwargs)

    def _finish(self, run_id: uuid.UUID, response: Any, failed: bool) -> None:
        with self._lock:
            run = self._runs.pop(run_id, None)
        if run is None:
            return
        release(run.held, run.tenant_id)
        reported = usage_of(response) if response is not None else None
        reported = reported if reported and any(reported) else None  # zeros reported mean nothing was reported
        if reported:
            i, o = reported
        else:
            i, o = _estimate(run.input_chars), _estimate(_output_chars(response)) if response is not None else 0
        if enabled():
            record(run.tenant_id, run.feature, input_tokens=i, output_tokens=o, estimated=not reported, failed=failed)
        from auto_ontology.server import agents_registry  # noqa: PLC0415

        agents_registry.record(run.tenant_id, run.feature, run.agent, model=run.model, input_tokens=i,
                               output_tokens=o, estimated=not reported, failed=failed,
                               duration_ms=int((time.monotonic() - run.started) * 1000))

    def on_llm_end(self, response: Any, *, run_id: uuid.UUID, **kwargs: Any) -> None:
        self._finish(run_id, response, False)

    def on_llm_error(self, error: BaseException, *, run_id: uuid.UUID, **kwargs: Any) -> None:
        self._finish(run_id, None, True)


GATE = AIGate()


# ----------------------------------------------------------------------------------------------- admin read

router = APIRouter()


def usage_report(tenant_id: str, days: int = 7) -> dict[str, Any]:
    today = _today()
    since = today - timedelta(days=days - 1)
    rows = STORE.report(tenant_id, since)
    lim = limits(tenant_id)

    def total(rs: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "calls": sum(int(r["calls"]) for r in rs),
            "failed_calls": sum(int(r["failed_calls"]) for r in rs),
            "input_tokens": sum(int(r["input_tokens"]) for r in rs),
            "output_tokens": sum(int(r["output_tokens"]) for r in rs),
            "estimated_calls": sum(int(r["estimated_calls"]) for r in rs),
            "est_cost": round(sum(float(r["est_cost"]) for r in rs), 4),
        }

    def by_feature(rs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        feats = sorted({r["feature"] for r in rs})
        return [{"feature": f, **total([r for r in rs if r["feature"] == f])} for f in feats]

    today_rows = [r for r in rows if r["day"] == today]
    used_chat = total([r for r in today_rows if r["feature"] in INTERACTIVE])
    used_bg = total([r for r in today_rows if r["feature"] not in INTERACTIVE])
    resets = datetime.combine(today + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    return {
        "tenant_id": tenant_id,
        "table": "ai_usage",
        "today": {"day": today.isoformat(), "by_feature": by_feature(today_rows), "total": total(today_rows)},
        "last_7_days": {
            "since": since.isoformat(),
            "by_feature": by_feature(rows),
            "by_day": [{"day": d.isoformat(), **total([r for r in rows if r["day"] == d])}
                       for d in sorted({r["day"] for r in rows})],
            "total": total(rows),
        },
        "limits": {
            "background": {"daily_calls": lim["daily_calls"], "daily_tokens": lim["daily_tokens"],
                           "used_calls": used_bg["calls"],
                           "used_tokens": used_bg["input_tokens"] + used_bg["output_tokens"]},
            "chat": {"daily_calls": lim["chat_daily_calls"], "daily_tokens": lim["chat_daily_tokens"],
                     "used_calls": used_chat["calls"],
                     "used_tokens": used_chat["input_tokens"] + used_chat["output_tokens"]},
            "max_inflight": lim["max_inflight"],
            "global_max_inflight": global_max_inflight(),
            "resets_at": resets.isoformat(),
            "enabled": enabled(),
        },
        "in_flight": in_flight().get(tenant_id, 0),
        "cost_basis": {"per_1k_input": _env_float("AI_COST_PER_1K_INPUT", 0.005),
                       "per_1k_output": _env_float("AI_COST_PER_1K_OUTPUT", 0.025),
                       "note": "an estimate from token counts; tokens are estimated from characters when the "
                               "provider reports none (estimated_calls)"},
    }


@router.get("/admin/ai-usage")
async def ai_usage(request: Request) -> dict[str, Any]:
    """Today's and the last seven days' AI use of the caller's organisation, per feature, with its limits."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = await run_in_threadpool(tenancy.require, request)
    uid = (request.headers.get(tenancy.USER_HEADER) or "").strip()
    if not await run_in_threadpool(tenancy.is_org_admin, uid, tenant.tenant_id):
        await run_in_threadpool(tenancy.record_denial, uid or None, tenant.tenant_id, "admin:ai-usage", "admin")
        raise HTTPException(403, "Administrators of this organisation only.")
    try:
        return await run_in_threadpool(usage_report, tenant.tenant_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("ai_budget: usage report failed")
        raise HTTPException(503, "AI usage is not available right now.") from exc


def install(app: Any) -> None:
    """Register the admin read route and turn every refused model call into a friendly 429/503 (never a 500)."""
    from fastapi.responses import JSONResponse  # noqa: PLC0415

    app.include_router(router, prefix="/api", tags=["ai-budget"])

    async def _refused(_request: Request, exc: Exception) -> JSONResponse:
        status = getattr(exc, "status_code", 503)
        return JSONResponse({"detail": str(exc), "reason": type(exc).__name__}, status_code=status)

    app.add_exception_handler(AIGateError, _refused)
