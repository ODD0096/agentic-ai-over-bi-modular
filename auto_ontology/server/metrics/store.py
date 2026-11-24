"""The metric versions people propose and approve (tables ``metric`` and ``metric_version``, Alembic 5d2f8a1c7e40).

Rules, enforced here rather than in the screen:

* a change is always a new version (``draft``); nothing is rewritten or deleted;
* a draft is approved by an administrator of the organisation; in *separated* approval mode (the same setting as
  forecast approval) the approver must be someone other than the person who proposed it — four eyes; in
  *administrator* mode one administrator may decide alone;
* approving makes the version the one in force from that moment; the version it replaces becomes ``retired`` and
  stays readable; turning a draft down retires it with the reason;
* the shipped definition (version 1) is written into the history the first time a change is proposed, so the
  history always starts at the definition the organisation actually used.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import and_, func, insert, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, ProgrammingError

from auto_ontology.dal.schema import metric as metric_t
from auto_ontology.dal.schema import metric_version as version_t
from auto_ontology.server.metrics.definition import MetricDef

logger = logging.getLogger(__name__)


class StoreError(Exception):
    """A change the store refuses (with the reason a person can act on)."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


def _default_engine() -> Engine:
    from auto_ontology.dal.session import get_engine  # noqa: PLC0415

    return get_engine()


# Seam the tests replace with a throw-away database.
engine_factory: Callable[[], Engine] = _default_engine


def _missing_table(exc: Exception) -> bool:
    orig = getattr(exc, "orig", None)
    return (
        getattr(orig, "sqlstate", None) == "42P01"
        or "UndefinedTable" in type(orig).__name__
    )


def read_versions(tenant_id: str) -> tuple[list[dict[str, Any]], str]:
    """Every stored version of the organisation's metrics, and the store's state (ok | not_migrated | unreachable)."""
    try:
        with engine_factory().connect() as conn:
            rows = (
                conn.execute(
                    select(version_t)
                    .where(version_t.c.tenant_id == tenant_id)
                    .order_by(version_t.c.metric_id, version_t.c.version)
                )
                .mappings()
                .all()
            )
        return [dict(r) for r in rows], "ok"
    except (ProgrammingError, DBAPIError) as e:
        if _missing_table(e):
            return [], "not_migrated"
        logger.warning("metric store unreadable", exc_info=True)
        return [], "unreachable"
    except Exception:  # noqa: BLE001 — no store: the shipped definitions are in force, and the registry says so
        logger.warning("metric store unreadable", exc_info=True)
        return [], "unreachable"


def _row(
    m: MetricDef, *, tenant_id: str, version: int, status: str, **extra: Any
) -> dict[str, Any]:
    d = m.public()
    d.pop("id", None)
    d.pop("status", None)
    return {
        "tenant_id": tenant_id,
        "metric_id": m.id,
        "version": version,
        "status": status,
        "name": m.name,
        "synonyms": list(m.synonyms),
        "expression": m.expression,
        "formula": m.formula,
        "unit": m.unit,
        "currency": m.currency,
        "grain": m.grain,
        "time_column": m.time_column,
        "dimensions": sorted(m.dimensions),
        "higher_is_better": m.higher_is_better,
        "definition": d,
        **extra,
    }


def _ensure(
    conn: Any,
    tenant_id: str,
    m: MetricDef,
    actor: str,
    shipped: MetricDef | None,
    shipped_owner: str | None,
) -> int | None:
    """The metric's row, and the shipped version 1 in its history (the definition the organisation used until now);
    returns the highest stored version."""
    exists = conn.execute(
        select(metric_t.c.metric_id)
        .where(and_(metric_t.c.tenant_id == tenant_id, metric_t.c.metric_id == m.id))
        .with_for_update()
    ).first()
    if exists is None:
        conn.execute(
            insert(metric_t).values(
                tenant_id=tenant_id,
                metric_id=m.id,
                module=m.module,
                name=m.name,
                created_by=actor,
            )
        )
    top = conn.execute(
        select(func.max(version_t.c.version)).where(
            and_(version_t.c.tenant_id == tenant_id, version_t.c.metric_id == m.id)
        )
    ).scalar()
    if top is None and shipped is not None:
        conn.execute(
            insert(version_t).values(
                **_row(
                    shipped,
                    tenant_id=tenant_id,
                    version=1,
                    status=shipped.status,
                    owner=shipped_owner,
                    proposed_by=None,
                    reason="Shipped with the module",
                    approver="module definition"
                    if shipped.status == "approved"
                    else None,
                )
            )
        )
        top = 1
    return top


def ensure_history(
    tenant_id: str, shipped: MetricDef, *, actor: str, owner: str | None = None
) -> None:
    """Write the shipped version 1 into the history (before a decision on it, e.g. a shipped draft)."""
    with engine_factory().begin() as conn:
        _ensure(conn, tenant_id, shipped, actor, shipped, owner)


def propose(
    tenant_id: str,
    m: MetricDef,
    *,
    actor: str,
    reason: str,
    shipped: MetricDef | None,
    shipped_owner: str | None = None,
    owner: str | None = None,
) -> int:
    """Store a proposed definition as a new draft version; returns its version number. *owner* names the person
    accountable for the definition (else the shipped definition's owner stays)."""
    now = datetime.now(timezone.utc)
    with engine_factory().begin() as conn:
        top = _ensure(conn, tenant_id, m, actor, shipped, shipped_owner)
        if conn.execute(
            select(func.count())
            .select_from(version_t)
            .where(
                and_(
                    version_t.c.tenant_id == tenant_id,
                    version_t.c.metric_id == m.id,
                    version_t.c.status == "draft",
                )
            )
        ).scalar():
            raise StoreError(
                "This metric already has a proposed change waiting for a decision; approve or turn it "
                "down first."
            )
        version = int(top or 0) + 1
        conn.execute(
            insert(version_t).values(
                **_row(
                    m,
                    tenant_id=tenant_id,
                    version=version,
                    status="draft",
                    owner=owner or shipped_owner,
                    proposed_by=actor,
                    proposed_at=now,
                    reason=reason,
                )
            )
        )
    return version


def decide(
    tenant_id: str,
    metric_id: str,
    version: int,
    *,
    actor: str,
    approve: bool,
    reason: str,
    mode: str,
    owner: str | None = None,
) -> dict[str, Any]:
    """Approve or turn down a draft. Approving always takes a second administrator: the person who proposed the change
    never approves it (screen audit 20 Nov 2026: one administrator could propose and approve a metric change, unlike
    widgets and prompts); in *separated* mode they may not turn it down either. An approved metric has a named owner:
    the version's, or *owner* given with the approval. ``mode``: the organisation's approval mode (admin | separated).
    """
    now = datetime.now(timezone.utc)
    with engine_factory().begin() as conn:
        row = (
            conn.execute(
                select(version_t)
                .where(
                    and_(
                        version_t.c.tenant_id == tenant_id,
                        version_t.c.metric_id == metric_id,
                        version_t.c.version == version,
                    )
                )
                .with_for_update()
            )
            .mappings()
            .first()
        )
        if row is None:
            raise StoreError("No such version of this metric.", 404)
        if row["status"] != "draft":
            raise StoreError(
                f"Version {version} is {row['status']}; only a proposed change is decided."
            )
        if row["proposed_by"] == actor and (approve or mode == "separated"):
            raise StoreError(
                "Two administrators: someone other than the person who proposed this change approves it.",
                403,
            )
        named = (owner or "").strip() or row["owner"]
        if approve and not named:
            raise StoreError("Name the metric's owner before approving it.", 422)
        where = and_(
            version_t.c.tenant_id == tenant_id, version_t.c.metric_id == metric_id
        )
        if approve:
            conn.execute(
                update(version_t)
                .where(and_(where, version_t.c.status == "approved"))
                .values(status="retired", retired_at=now)
            )
            conn.execute(
                update(version_t)
                .where(and_(where, version_t.c.version == version))
                .values(
                    status="approved",
                    approver=actor,
                    approved_at=now,
                    effective_from=now,
                    owner=named,
                )
            )
        else:
            conn.execute(
                update(version_t)
                .where(and_(where, version_t.c.version == version))
                .values(
                    status="retired",
                    retired_at=now,
                    approver=actor,
                    reason=f"{row['reason'] or ''} — turned down: {reason}".strip(" —"),
                )
            )
    return {
        "metric": metric_id,
        "version": version,
        "status": "approved" if approve else "retired",
    }
