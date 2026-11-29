"""Company Brain · the publication outbox (ROADMAP V3.1 M7 B-02).

A validated finance event — an accepted variance case (WS4 G1), a released outlook (WS5 G1 / W02 G4), a published
official forecast run — is written to ``brain_outbox`` in the same transaction as the approval it records, next to
the hash-chained audit event. The projector then writes the certified facts from it, idempotently:

- **One event per source version.** ``(tenant, kind, source_ref, source_version)`` is unique: approving or publishing
  the same version twice enqueues once, and projecting it twice writes nothing new.
- **An independent checksum.** The event carries a checksum of the source record's certified figures, computed when it
  is enqueued. The projector computes it again from the source as it is now; when they differ, the source moved on
  after the approval and the event is ``stale`` — nothing is certified from it (a newer event follows the new version).
- **Failures are visible and retried.** A projection that raises is retried up to ``MAX_ATTEMPTS`` times, then
  ``failed`` with its error; until it succeeds, the facts read as ``PROJECTION_PENDING``. A row its schema rejects
  (B-01) is ``rejected``.
- **Superseded runs.** The Brain serves each prediction's latest approved run; an event of an earlier run is
  ``superseded`` (no facts written, not an error).
- **Reprocessing.** An administrator can put the events of a kind back to ``pending`` with a reason (audited); the
  projection is idempotent, so reprocessing never doubles a fact.
- **Catch-up.** ``sweep`` enqueues the approved or published records that have no event (records from before the
  outbox, and the forecast publication, which commits on its own connection).
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Literal

from fastapi import HTTPException

from auto_ontology.server.fpa import store

logger = logging.getLogger(__name__)
Kind = Literal["variance_case", "released_outlook", "approved_forecast"]
KINDS: tuple[str, ...] = ("variance_case", "released_outlook", "approved_forecast")
MAX_ATTEMPTS = 5

DDL = """
CREATE TABLE IF NOT EXISTS brain_outbox (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, kind text NOT NULL, source_ref text NOT NULL,
    source_version text NOT NULL, checksum text NOT NULL, status text NOT NULL DEFAULT 'pending',
    attempts int NOT NULL DEFAULT 0, error text, facts_written int NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(), processed_at timestamptz,
    UNIQUE (tenant_id, kind, source_ref, source_version));
CREATE INDEX IF NOT EXISTS brain_outbox_pending ON brain_outbox (tenant_id, status) WHERE status = 'pending';
"""
_ready: set[str] = set()  # the databases whose outbox table exists (tests and tools switch tenancy.DB)


def _ensure() -> None:
    from auto_ontology.server import tenancy  # noqa: PLC0415

    if tenancy.DB not in _ready:
        store.ensure()
        with store.tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('brain_outbox_ddl'))")
            cur.execute(DDL)
        _ready.add(tenancy.DB)


def _one(cur: Any, sql: str, args: tuple) -> dict[str, Any] | None:
    """One row, inside the caller's transaction when there is one (so an approval being committed is seen)."""
    if cur is None:
        return store.q(sql, args, one=True)
    r = cur.execute(sql, args).fetchone()
    return store.row(r) if r else None


def _sum(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


# ----------------------------------------------------------------------------------------------- source checksums


def _variance_source(tenant_id: str, case_id: str, cur: Any = None) -> tuple[str, str] | None:
    """(source version, checksum) of an accepted case as it is now; None when it is not accepted on its revision."""
    c = _one(cur, "SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s", (tenant_id, case_id))
    r = (c or {}).get("review") or {}
    if not c or c["state"] != "closed" or c.get("stale") or r.get("accepted_revision") != c["revision"]:
        return None
    figures = {"case": case_id, "revision": c["revision"], "source_hash": c["source_hash"], "variance": c["variance"],
               "actual": c["actual"], "budget": c["budget"], "accepted_by": r.get("accepted_by")}
    return str(c["source_hash"]), _sum(figures)


def _outlook_source(tenant_id: str, plan_id: str, cur: Any = None) -> tuple[str, str] | None:
    """(pinned input hash, checksum) of a released outlook; None when it is not the published one or not pinned."""
    p = _one(cur, "SELECT id, status, published_by, published_at FROM fpa_plan WHERE tenant_id=%s AND id=%s "
                  "AND kind='forecast'", (tenant_id, plan_id))
    snap = _one(cur, "SELECT input_hash FROM fpa_plan_snapshot WHERE tenant_id=%s AND plan_id=%s", (tenant_id, plan_id))
    if not p or p["status"] != "published" or not snap:
        return None
    return snap["input_hash"], _sum({"plan": plan_id, "input_hash": snap["input_hash"], "published_by": p["published_by"],
                                     "published_at": p["published_at"]})


def _forecast_source(tenant_id: str, run_id: str, cur: Any = None) -> tuple[str, str] | None:
    """(run, checksum of its published values) of an official run published to the warehouse; None otherwise."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415
    from auto_ontology.server.predict import store as ps  # noqa: PLC0415

    run = ps.q("SELECT id, publication_status FROM pi_forecast_run WHERE id=%s AND tenant_id=%s", (int(run_id), tenant_id),
               one=True)
    if not run or run["publication_status"] != "published":
        return None
    values = sorted((str(v["target_date"])[:10], v["entity_id"], v["predicted_value"])
                    for v in approved.values(tenant_id, int(run_id)))
    return f"run:{run_id}", _sum({"run": run_id, "values": values})


SOURCES = {"variance_case": _variance_source, "released_outlook": _outlook_source, "approved_forecast": _forecast_source}


# ----------------------------------------------------------------------------------------------- enqueue


def enqueue(cur: Any, tenant_id: str, kind: Kind, source_ref: str, source_version: str, checksum: str) -> bool:
    """Write the event inside the caller's transaction (it commits with the approval, or not at all). Idempotent per
    source version. Returns whether it is new."""
    _ensure()
    n = cur.execute("INSERT INTO brain_outbox (tenant_id, kind, source_ref, source_version, checksum) VALUES "
                    "(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", (tenant_id, kind, source_ref, source_version, checksum))
    return bool(getattr(n, "rowcount", 0))


def enqueue_source(cur: Any, tenant_id: str, kind: Kind, source_ref: str) -> bool:
    """Enqueue the source record as it is in the caller's transaction (no event when it is not approved or
    published)."""
    src = SOURCES[kind](tenant_id, source_ref, cur)
    return bool(src) and enqueue(cur, tenant_id, kind, source_ref, *src)


def sweep(tenant_id: str) -> int:
    """Enqueue every approved or published record that has no event yet. Returns events added."""
    _ensure()
    finders = {
        "variance_case": lambda: [r["id"] for r in store.q(
            "SELECT id FROM fpa_variance_case WHERE tenant_id=%s AND state='closed' AND source_hash IS NOT NULL "
            "AND (review ? 'accepted_by')", (tenant_id,))],
        "released_outlook": lambda: [r["id"] for r in store.q(
            "SELECT id FROM fpa_plan WHERE tenant_id=%s AND kind='forecast' AND status='published'", (tenant_id,))],
        # each prediction's current approved run (the Brain serves that one; earlier runs were certified in their time)
        "approved_forecast": lambda: [str(h["forecast_run_id"]) for h in _latest_runs(tenant_id)],
    }
    todo: list[tuple[str, str]] = []
    for kind, find in finders.items():
        try:  # one source that cannot be read (a module not set up) does not stop the others
            todo += [(kind, ref) for ref in find()]
        except Exception as exc:  # noqa: BLE001
            logger.info("brain outbox sweep: %s not read for %s: %s", kind, tenant_id, str(exc).splitlines()[0][:160])
    have = {(r["kind"], r["source_ref"], r["source_version"]) for r in store.q(
        "SELECT kind, source_ref, source_version FROM brain_outbox WHERE tenant_id=%s", (tenant_id,))}
    runs_done = {ref for k, ref, _v in have if k == "approved_forecast"}  # a published run's values never change
    n = 0
    with store.tx() as cur:
        for kind, ref in todo:
            if kind == "approved_forecast" and ref in runs_done:
                continue
            src = SOURCES[kind](tenant_id, ref)
            if src and (kind, ref, src[0]) not in have:
                n += enqueue(cur, tenant_id, kind, ref, *src)  # type: ignore[arg-type]
    return n


# ----------------------------------------------------------------------------------------------- the projector


def _latest_runs(tenant_id: str) -> list[dict[str, Any]]:
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    return approved.latest(tenant_id)


class Superseded(Exception):
    """The run is no longer its prediction's latest: the Brain serves the latest run, so none is written for this one."""


def _project(tenant_id: str, kind: str, ref: str) -> int:
    from . import facts  # noqa: PLC0415

    if kind == "variance_case":
        return int(facts.project_variance_case(tenant_id, ref))
    if kind == "released_outlook":
        plan = store.q("SELECT id, name, published_by, published_at FROM fpa_plan WHERE tenant_id=%s AND id=%s",
                       (tenant_id, ref), one=True)
        return facts.project_outlook(tenant_id, plan) if plan else 0
    h = next((x for x in facts._forecast_rows(tenant_id) if str(x["forecast_run_id"]) == ref), None)  # noqa: SLF001
    if h is None:
        raise Superseded(ref)
    return facts.project_forecast_run(tenant_id, h)


def _certified(tenant_id: str, kind: str, ref: str, version: str) -> bool:
    """Whether the Brain holds the facts of this source version (written now or before: idempotent)."""
    where = {"variance_case": ("business_object_id=%s AND source_version=%s", (f"variance:{ref}", version)),
             "released_outlook": ("source_ref=%s AND source_version=%s", (f"fpa_plan_snapshot:{ref}", version)),
             "approved_forecast": ("source_version=%s", (version,))}[kind]
    return bool(store.q(f"SELECT 1 FROM brain_fact WHERE tenant_id=%s AND kind=%s AND {where[0]} LIMIT 1",  # noqa: S608
                        (tenant_id, kind, *where[1])))


def _rejected(tenant_id: str, kind: str, ref: str, since: Any) -> bool:
    """Whether the projector's schema check (B-01) rejected a row of this source since the event was claimed."""
    rows = store.q("SELECT 1 FROM work_event WHERE tenant_id=%s AND event_type='brain_fact_rejected' AND occurred_at>=%s "
                   "AND payload->>'kind'=%s AND correlation_id LIKE %s LIMIT 1",
                   (tenant_id, since, kind, f"%{ref}%"))
    return bool(rows)


def drain(tenant_id: str, limit: int = 50) -> dict[str, int]:
    """Project the pending events of the organisation, oldest first, each claimed once (``SKIP LOCKED``: two drains
    never project the same event at the same time). Returns the count per outcome."""
    _ensure()
    out = {"projected": 0, "stale": 0, "superseded": 0, "rejected": 0, "failed": 0, "retry": 0}
    tried: list[int] = [0]  # an event retried in this drain is not claimed again by it (no head-of-line blocking)
    for _ in range(limit):
        with store.tx() as cur:
            ev = cur.execute("SELECT * FROM brain_outbox WHERE tenant_id=%s AND status='pending' AND id <> ALL(%s) "
                             "ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED", (tenant_id, tried)).fetchone()
            if not ev:
                break
            ev = store.row(ev)
            now = cur.execute("SELECT now() AS t").fetchone()
            started = store.row(now)["t"]
            try:
                src = SOURCES[ev["kind"]](tenant_id, ev["source_ref"])
                if src is None or src != (ev["source_version"], ev["checksum"]):
                    # the source moved on (or is no longer approved) after the event: nothing certified from it
                    status, written, error = "stale", 0, "the source changed after the event"
                else:
                    try:
                        written = _project(tenant_id, ev["kind"], ev["source_ref"])
                    except Superseded:
                        cur.execute("UPDATE brain_outbox SET status='superseded', attempts=attempts+1, error=NULL, "
                                    "processed_at=now() WHERE id=%s", (ev["id"],))
                        out["superseded"] += 1
                        continue
                    if _rejected(tenant_id, ev["kind"], ev["source_ref"], started):
                        status, error = "rejected", "a fact did not meet its object schema"
                    elif not _certified(tenant_id, ev["kind"], ev["source_ref"], ev["source_version"]):
                        raise RuntimeError("the projection wrote no fact for this source version")
                    else:
                        status, error = "projected", None
            except Exception as exc:  # noqa: BLE001 — retried, then failed, with the reason; the approval stands
                logger.warning("brain outbox %s (%s %s) failed: %s", ev["id"], ev["kind"], ev["source_ref"], exc)
                attempts = ev["attempts"] + 1
                status = "failed" if attempts >= MAX_ATTEMPTS else "pending"
                cur.execute("UPDATE brain_outbox SET attempts=%s, status=%s, error=%s, processed_at=now() WHERE id=%s",
                            (attempts, status, str(exc)[:500], ev["id"]))
                out["failed" if status == "failed" else "retry"] += 1
                tried.append(ev["id"])  # tried again on the next drain, not in a tight loop
                continue
            cur.execute("UPDATE brain_outbox SET status=%s, attempts=attempts+1, error=%s, facts_written=%s, "
                        "processed_at=now() WHERE id=%s", (status, error, written, ev["id"]))
            out[status] += 1
    return out


_swept: dict[str, float] = {}
SWEEP_EVERY = 30.0


def catch_up(tenant_id: str) -> dict[str, int]:
    """Sweep (at most every SWEEP_EVERY seconds per organisation), then drain: what every Brain read runs first, so a
    fact is certified once its event is processed."""
    import time  # noqa: PLC0415

    try:
        if time.monotonic() - _swept.get(tenant_id, -1e9) >= SWEEP_EVERY:
            sweep(tenant_id)
            _swept[tenant_id] = time.monotonic()
    except Exception as exc:  # noqa: BLE001 — the events already there are still projected below
        logger.warning("brain outbox sweep failed for %s: %s", tenant_id, exc)
    try:
        return drain(tenant_id)
    except Exception as exc:  # noqa: BLE001 — a read never fails on the projector; pending facts say so
        logger.warning("brain outbox drain failed for %s: %s", tenant_id, exc)
        return {}


def pending(tenant_id: str, kind: str, source_ref: str) -> bool:
    """Whether an event of this source is waiting or failed (its facts read as ``PROJECTION_PENDING``)."""
    _ensure()
    return bool(store.q("SELECT 1 FROM brain_outbox WHERE tenant_id=%s AND kind=%s AND source_ref=%s "
                        "AND status IN ('pending', 'failed') LIMIT 1", (tenant_id, kind, source_ref)))


def status(tenant_id: str) -> dict[str, Any]:
    """Events per kind and status, and the failed ones with their error (Admin)."""
    _ensure()
    counts: dict[str, dict[str, int]] = {}
    for r in store.q("SELECT kind, status, count(*) AS n FROM brain_outbox WHERE tenant_id=%s GROUP BY 1, 2", (tenant_id,)):
        counts.setdefault(r["kind"], {})[r["status"]] = int(r["n"])
    failed = store.q("SELECT id, kind, source_ref, source_version, attempts, error, processed_at FROM brain_outbox "
                     "WHERE tenant_id=%s AND status IN ('failed', 'rejected') ORDER BY id DESC LIMIT 50", (tenant_id,))
    return {"counts": counts, "failed": [{**r, "processed_at": str(r["processed_at"])} for r in failed]}


def reprocess(tenant_id: str, actor: str, kind: str | None, reason: str) -> int:
    """An administrator puts the events of a kind (or all) back to pending, with a reason (audited). Idempotent
    projection: a fact already written is not written again; one that failed or was missing is."""
    if kind is not None and kind not in KINDS:
        raise HTTPException(422, "Unknown kind.")
    if len((reason or "").strip()) < 10:
        raise HTTPException(422, "Give the reason in at least 10 characters.")
    _ensure()
    with store.tx() as cur:
        n = cur.execute("UPDATE brain_outbox SET status='pending', attempts=0, error=NULL WHERE tenant_id=%s"
                        + (" AND kind=%s" if kind else "") + " AND status<>'pending'",
                        (tenant_id, kind) if kind else (tenant_id,)).rowcount
        store.event(cur, tenant_id, "brain_outbox_reprocessed", actor_type="human", actor_id=actor,
                    correlation_id=f"brain-outbox:{kind or 'all'}", origin_service="brain",
                    reason=reason.strip()[:500], payload={"kind": kind, "events": n})
    return n
