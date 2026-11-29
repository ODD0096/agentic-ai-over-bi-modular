"""Company Brain · certified business facts — the first, minimal piece (ROADMAP V3.1 M2 FF-V-09, V-10).

A certified fact is the business projection of an approved record in its owning module, never a second ledger: it
holds the value and points back to the source record and the version it was approved on. The first kind is the
**accepted variance case** (WS4, gate G1): one entity's P&L line, one closed month, against one budget version, with
its commentary. The contract is the design document's semantic query shape::

    {business_object_id, metric_id, entity_id, period, unit, certified_value, source_version, as_of, certification,
     evidence_refs, owner_module, data_scope}

Rules (the design document, §4.1 and "Certified object consistency"):

- **Only approved records are certified.** A case is projected when the Head of FP&A accepts it (G1); drafts stay in
  the module and are never served as Brain facts.
- **Idempotent projection.** Projecting the same approved revision again changes nothing; the module's approval
  stands even when projection fails, and the read says ``PROJECTION_PENDING`` instead of inventing a fact.
- **No stale truth.** When the source record moves on (a late posting writes a new revision of the case), the fact is
  read as ``STALE`` with both versions — never as current.
- **Conflict is never truth (B-05).** A stored value that differs from its source at the same version is read as
  ``CONFLICT`` with both figures, never as current.
- **Access before existence.** A person without the owning module sees no fact, no count and no title: an empty list,
  and 404 for a fact asked for by id.
"""

from __future__ import annotations

from typing import Any, Literal

import logging

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from auto_ontology.server.fpa import store

from . import objects, outbox

Certification = Literal["CERTIFIED", "STALE", "PROJECTION_PENDING", "CONFLICT"]
#: the largest difference read as the same figure (the store keeps four decimals)
TOLERANCE = 0.0001
MODULE = "budgeting_fpa"
logger = logging.getLogger(__name__)

DDL = """
CREATE TABLE IF NOT EXISTS brain_fact (
    tenant_id text NOT NULL, business_object_id text NOT NULL, kind text NOT NULL, owner_module text NOT NULL,
    metric_id text NOT NULL, entity_id text NOT NULL, period text NOT NULL, unit text NOT NULL,
    certified_value numeric(18,4), source_version text NOT NULL, source_ref text NOT NULL, approved_by text NOT NULL,
    content jsonb NOT NULL DEFAULT '{}', projected_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, business_object_id, source_version));
"""
_ready = False


class Fact(BaseModel):
    business_object_id: str
    kind: str
    metric_id: str
    entity_id: str
    period: str
    unit: str
    certified_value: float | None
    source_version: str
    as_of: str | None
    certification: Certification
    evidence_refs: list[str]
    owner_module: str
    data_scope: dict[str, Any]
    content: dict[str, Any]
    approved_by: str | None = None
    # the typed business object (B-01): VarianceResult, PredictiveForecastRun or OfficialOutlook; None while pending
    object_type: str | None = None
    object: dict[str, Any] | None = None


def _typed(f: Fact) -> Fact:
    """The fact with its typed business object. A certified or stale fact is built from its stored row; one that is
    still pending has no object yet."""
    kind = f.kind
    out = f.model_copy(update={"object_type": objects.OBJECT_OF_KIND.get(kind)})
    if f.certification == "PROJECTION_PENDING":
        return out
    row = {**f.model_dump(), "source_ref": next(iter(f.evidence_refs), "")}
    try:
        obj = objects.build(kind, row, f.certification).model_dump(mode="json")
    except (ValidationError, ValueError, KeyError, TypeError) as exc:  # a row stored before B-01 that does not validate
        logger.warning("brain fact %s has no valid %s: %s", f.business_object_id, out.object_type, exc)
        return out.model_copy(update={"content": {**f.content, "object_error": "does not meet its object schema"}})
    return out.model_copy(update={"object": obj})


def _valid(cur: Any, tenant_id: str, kind: str, row: dict[str, Any]) -> bool:
    """A row is certified only when it meets its object schema (B-01); a rejected one is recorded, never served."""
    errors = objects.check(kind, row)
    if errors:
        store.event(cur, tenant_id, "brain_fact_rejected", actor_type="system", actor_id="brain",
                    correlation_id=row["source_ref"], origin_service="brain",
                    payload={"kind": kind, "fact": row["business_object_id"], "errors": errors[:10]})
    return not errors


def _ensure() -> None:
    global _ready
    if not _ready:
        store.ensure()
        with store.tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('brain_fact_ddl'))")
            cur.execute(DDL)
        _ready = True


def _may_read(tenant_id: str, uid: str | None, module: str = MODULE) -> bool:
    from auto_ontology.server.packs import admin  # noqa: PLC0415

    return admin.person_has_module(tenant_id, uid, module)


def project_variance_case(tenant_id: str, case_id: str) -> bool:
    """Project an accepted case (G1) as a certified fact; idempotent per approved revision. Returns whether a fact was
    written now. A case that is not accepted on its current revision is never projected."""
    _ensure()
    c = store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s", (tenant_id, case_id), one=True)
    r = (c or {}).get("review") or {}
    if not c or c["state"] != "closed" or c.get("stale") or r.get("accepted_revision") != c["revision"]:
        return False
    m = c.get("materiality") or {}
    content = {"entity_name": m.get("entity_name"), "line": c["line"], "actual": float(c["actual"]),
               "budget": float(c["budget"]), "comparison": c.get("comparison"), "comparison_name": m.get("comparison_name"),
               "commentary": r.get("commentary"), "reasons": r.get("reasons") or [], "owner_answer": r.get("owner_answer"),
               "revision": c["revision"], "why_material": m.get("why")}
    row = {"business_object_id": f"variance:{case_id}", "owner_module": MODULE,
           "metric_id": f"variance_vs_budget:{c['line']}", "entity_id": c["entity_id"], "period": c["period"],
           "unit": "USD m", "certified_value": c["variance"], "source_version": c["source_hash"],
           "source_ref": f"fpa_variance_case:{case_id}@r{c['revision']}", "approved_by": r.get("accepted_by"),
           "content": content}
    with store.tx() as cur:
        if not _valid(cur, tenant_id, "variance_case", row):
            return False
        n = cur.execute(
            "INSERT INTO brain_fact (tenant_id, business_object_id, kind, owner_module, metric_id, entity_id, period, unit, "
            "certified_value, source_version, source_ref, approved_by, content) "
            "VALUES (%s,%s,'variance_case',%s,%s,%s,%s,'USD m',%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (tenant_id, f"variance:{case_id}", MODULE, f"variance_vs_budget:{c['line']}", c["entity_id"], c["period"],
             c["variance"], c["source_hash"], f"fpa_variance_case:{case_id}@r{c['revision']}", r.get("accepted_by"),
             store.j(content))).rowcount
        if n:
            store.event(cur, tenant_id, "brain_fact_projected", actor_type="system", actor_id="brain",
                        correlation_id=f"fpa-variance:{case_id}", origin_service="brain",
                        payload={"fact": f"variance:{case_id}", "source_version": c["source_hash"]})
    return bool(n)


def variance_facts(tenant_id: str, uid: str | None, period: str | None = None) -> list[Fact]:
    """The certified variance facts this person may read (none without the module): each accepted case's newest
    projection, read against its source case — ``STALE`` when the case has moved on, ``PROJECTION_PENDING`` for an
    accepted case whose projection has not been written."""
    if not _may_read(tenant_id, uid):
        return []
    from auto_ontology.server.fpa import data, scope as sc  # noqa: PLC0415

    s = sc.of(tenant_id, uid or "")
    if s.empty:  # no FP&A data scope: no variance fact (an administrator is no exception)
        return []
    h = data.hierarchy(tenant_id) if not s.all and not s.empty else None
    _ensure()
    outbox.catch_up(tenant_id)  # B-02: accepted cases are certified through the outbox
    cases = store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND source_hash IS NOT NULL"
                    + (" AND period=%s" if period else "") + " AND (review ? 'accepted_by')",
                    (tenant_id, period) if period else (tenant_id,))
    facts = {f["business_object_id"]: f for f in store.q(
        "SELECT DISTINCT ON (business_object_id) * FROM brain_fact WHERE tenant_id=%s AND kind='variance_case' "
        "ORDER BY business_object_id, projected_at DESC", (tenant_id,))}
    out: list[Fact] = []
    for c in cases:
        if h is not None and not s.allows(c["entity_id"], h=h):  # TS-P0-01: the person's entities only
            continue
        bid = f"variance:{c['id']}"
        f = facts.get(bid)
        if f is None:
            accepted_now = c["state"] == "closed" and (c.get("review") or {}).get("accepted_revision") == c["revision"]
            if not accepted_now:
                continue  # accepted once, revised since and not accepted again: nothing certified to show
        if f is None:  # its outbox event is waiting, retrying or failed (Admin -> Brain outbox)
            out.append(Fact(business_object_id=bid, kind="variance_case", metric_id=f"variance_vs_budget:{c['line']}",
                            entity_id=c["entity_id"], period=c["period"], unit="USD m", certified_value=None,
                            source_version=c["source_hash"], as_of=None, certification="PROJECTION_PENDING",
                            evidence_refs=[f"fpa_variance_case:{c['id']}@r{c['revision']}"], owner_module=MODULE,
                            data_scope={"entity_id": c["entity_id"]}, content={}))
            continue
        current = f["source_version"] == c["source_hash"] and c["state"] == "closed"
        conflict = current and abs(float(f["certified_value"]) - float(c["variance"])) > TOLERANCE
        content = {**f["content"], **({} if current and not conflict else
                                      {"current_source_version": c["source_hash"], "current_revision": c["revision"],
                                       "current_value": float(c["variance"])})}
        out.append(Fact(business_object_id=bid, kind="variance_case", metric_id=f["metric_id"], entity_id=f["entity_id"],
                        period=f["period"], unit=f["unit"], certified_value=float(f["certified_value"]),
                        source_version=f["source_version"], as_of=str(f["projected_at"]),
                        certification="CONFLICT" if conflict else "CERTIFIED" if current else "STALE",
                        evidence_refs=[f["source_ref"]],
                        owner_module=f["owner_module"], data_scope={"entity_id": f["entity_id"]}, content=content,
                        approved_by=f.get("approved_by")))
    return [_typed(x) for x in out]


# ----------------------------------------------------------------------------------------------- approved forecasts

FORECAST_MODULE = "predictive_intelligence"
NOT_AN_OUTLOOK = ("A model forecast from Predictive Intelligence, approved for production; it is not the released "
                  "business outlook (Latest Estimate, forecast cycle gate G4).")


def _may_read_forecasts(tenant_id: str, uid: str | None) -> bool:
    """Official forecasts are company-level (PF-P1-07): a member reads them unless their FP&A scope is narrower."""
    from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

    return bool(uid) and not fpa_forecast.limited(tenant_id, uid or "")


def _forecast_rows(tenant_id: str) -> list[dict[str, Any]]:
    """Each prediction's latest approved run with its values (the run's first entity) and publication state."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415
    from auto_ontology.server.predict import store as ps  # noqa: PLC0415

    out = []
    for h in approved.latest(tenant_id):
        run = ps.q("SELECT publication_status, published_to, published_at FROM pi_forecast_run WHERE id=%s AND tenant_id=%s",
                   (h["forecast_run_id"], tenant_id), one=True) or {}
        out.append({**h, **run, "values": approved.values(tenant_id, h["forecast_run_id"]),
                    "approved_by_name": approved.approver_name(h.get("authorized_by"))})
    return out


def project_forecast_run(tenant_id: str, h: dict[str, Any]) -> int:
    """Project a published approved run's months as certified facts; idempotent per run. Returns facts written now.
    A run that is not published to the organisation's warehouse is never projected (its values are not yet fixed)."""
    if h.get("publication_status") != "published":
        return 0
    _ensure()
    n = 0
    with store.tx() as cur:
        for v in h["values"]:
            month = str(v["target_date"])[:7]
            bid = f"forecast:{h['spec_id']}:{month}"
            content = {"prediction": h["prediction"], "model_version": h["model_version"],
                       "as_of": str(h["prediction_as_of"])[:10], "lower_80": v["lower_80"], "upper_80": v["upper_80"],
                       "lower_95": v["lower_95"], "upper_95": v["upper_95"], "approved_by_name": h.get("approved_by_name"),
                       "published_to": h.get("published_to"), "not_an_outlook": NOT_AN_OUTLOOK}
            row = {"business_object_id": bid, "owner_module": FORECAST_MODULE, "metric_id": f"forecast:{h['prediction']}",
                   "entity_id": f"{v['entity_type']}:{v['entity_id']}", "period": month,
                   "unit": v.get("unit") or h.get("unit") or "", "certified_value": v["predicted_value"],
                   "source_version": f"run:{h['forecast_run_id']}", "source_ref": f"pi_forecast_run:{h['forecast_run_id']}#{month}",
                   "approved_by": h.get("authorized_by") or "", "content": content}
            if not _valid(cur, tenant_id, "approved_forecast", row):
                continue
            k = cur.execute(
                "INSERT INTO brain_fact (tenant_id, business_object_id, kind, owner_module, metric_id, entity_id, period, "
                "unit, certified_value, source_version, source_ref, approved_by, content) "
                "VALUES (%s,%s,'approved_forecast',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (tenant_id, bid, FORECAST_MODULE, f"forecast:{h['prediction']}", f"{v['entity_type']}:{v['entity_id']}",
                 month, v.get("unit") or h.get("unit") or "", v["predicted_value"], f"run:{h['forecast_run_id']}",
                 f"pi_forecast_run:{h['forecast_run_id']}#{month}", h.get("authorized_by") or "", store.j(content))).rowcount
            n += k
        if n:
            store.event(cur, tenant_id, "brain_fact_projected", actor_type="system", actor_id="brain",
                        correlation_id=f"forecast-run:{h['forecast_run_id']}", origin_service="brain",
                        payload={"kind": "approved_forecast", "run": h["forecast_run_id"], "facts": n})
    return n


def forecast_facts(tenant_id: str, uid: str | None, period: str | None = None) -> list[Fact]:
    """Each prediction's current approved forecast, month by month: ``CERTIFIED`` once its run is published to the
    warehouse, ``PROJECTION_PENDING`` while publication is pending or failed (no value then). Only the latest approved
    run is current; earlier runs' facts stay stored as history and are not served."""
    if not _may_read_forecasts(tenant_id, uid):
        return []
    out: list[Fact] = []
    outbox.catch_up(tenant_id)  # B-02: published runs are certified through the outbox
    for h in _forecast_rows(tenant_id):
        published = h.get("publication_status") == "published"
        for v in h["values"]:
            month = str(v["target_date"])[:7]
            if period and month != period:
                continue
            bid, ref = f"forecast:{h['spec_id']}:{month}", f"pi_forecast_run:{h['forecast_run_id']}#{month}"
            f = store.q("SELECT * FROM brain_fact WHERE tenant_id=%s AND business_object_id=%s AND source_version=%s",
                        (tenant_id, bid, f"run:{h['forecast_run_id']}"), one=True) if published else None
            stored = float(f["certified_value"]) if f and f["certified_value"] is not None else None
            conflict = (stored is not None and v.get("predicted_value") is not None
                        and abs(stored - float(v["predicted_value"])) > TOLERANCE)
            out.append(Fact(business_object_id=bid, kind="approved_forecast", metric_id=f"forecast:{h['prediction']}",
                            entity_id=f"{v['entity_type']}:{v['entity_id']}", period=month,
                            unit=v.get("unit") or h.get("unit") or "", certified_value=stored,
                            source_version=f"run:{h['forecast_run_id']}", as_of=str(f["projected_at"]) if f else None,
                            certification="CONFLICT" if conflict else "CERTIFIED" if f else "PROJECTION_PENDING",
                            evidence_refs=[ref], owner_module=FORECAST_MODULE, data_scope={"organisation": tenant_id},
                            content={**f["content"], **({"current_value": float(v["predicted_value"])} if conflict else {})}
                            if f else {"prediction": h["prediction"],
                                                            "publication": h.get("publication_status"),
                                                            "not_an_outlook": NOT_AN_OUTLOOK},
                            approved_by=f.get("approved_by") if f else None))
    return [_typed(x) for x in out]


# ----------------------------------------------------------------------------------------------- released outlook

OUTLOOK_LINES = {"pl": ("revenue", "cogs", "gross_profit", "personnel", "other_opex", "ebitda", "depreciation", "ebit",
                        "interest", "tax", "net_profit"),
                 "cf": ("cfo", "cfi", "cff", "closing_cash")}


def _outlook_lines() -> dict[str, tuple[str, ...]]:
    from modules.budgeting_fpa.engine import statements as S  # noqa: PLC0415

    return {**OUTLOOK_LINES, "bs": tuple(S.BS_LINES)}


def project_outlook(tenant_id: str, plan: dict[str, Any]) -> int:
    """Project a released (published) outlook's statements as certified facts — group and each entity, every forward
    month — from its pinned input (FF-FF-04), only when the recalculated input hash equals the pinned one; idempotent
    per pin. Returns facts written now."""
    from auto_ontology.server.fpa import model  # noqa: PLC0415

    snap = store.q("SELECT input_hash, cutoff, pinned_by, how FROM fpa_plan_snapshot WHERE tenant_id=%s AND plan_id=%s",
                   (tenant_id, plan["id"]), one=True)
    if not snap:
        return 0
    inp, res = model.run(tenant_id, plan["id"])
    if res.input_hash != snap["input_hash"]:
        return 0  # never certify figures that are not the released ones
    _ensure()
    from auto_ontology.server.fpa import data  # noqa: PLC0415

    company = (data.read(tenant_id, "company") or [{}])[0]
    unit = company.get("reporting_currency") or ""
    n = 0
    with store.tx() as cur:
        for ent in [None, *[e.entity_id for e in inp.entities]]:
            lines = res.lines(ent)
            for section, names in _outlook_lines().items():
                for line in names:
                    for period, value in (lines.get(line) or {}).items():
                        if value is None:
                            continue
                        bid = f"outlook:{plan['id']}:{ent or 'group'}:{line}:{period}"
                        content = {"plan": plan["id"], "plan_name": plan["name"], "section": section,
                                   "line": line, "cutoff": snap["cutoff"], "released": snap["how"],
                                   "published_at": str(plan.get("published_at") or "")}
                        row = {"business_object_id": bid, "owner_module": MODULE, "metric_id": f"{section}:{line}",
                               "entity_id": ent or "group", "period": period, "unit": unit, "certified_value": value,
                               "source_version": snap["input_hash"], "source_ref": f"fpa_plan_snapshot:{plan['id']}",
                               "approved_by": plan.get("published_by") or "", "content": content}
                        if not _valid(cur, tenant_id, "released_outlook", row):
                            continue
                        n += cur.execute(
                            "INSERT INTO brain_fact (tenant_id, business_object_id, kind, owner_module, metric_id, "
                            "entity_id, period, unit, certified_value, source_version, source_ref, approved_by, content) "
                            "VALUES (%s,%s,'released_outlook',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                            (tenant_id, bid, MODULE, f"{section}:{line}", ent or "group", period, unit, value,
                             snap["input_hash"], f"fpa_plan_snapshot:{plan['id']}", plan.get("published_by") or "",
                             store.j(content))).rowcount
        if n:
            store.event(cur, tenant_id, "brain_fact_projected", actor_type="system", actor_id="brain",
                        correlation_id=f"fpa-plan:{plan['id']}", origin_service="brain",
                        payload={"kind": "released_outlook", "plan": plan["id"], "facts": n})
    return n


def released_plan(tenant_id: str) -> dict[str, Any] | None:
    """The released outlook: the newest published forecast version, with its pinned input hash (None when none)."""
    plan = store.q("SELECT id, name, published_by, published_at FROM fpa_plan WHERE tenant_id=%s AND kind='forecast' "
                   "AND status='published' ORDER BY published_at DESC NULLS LAST LIMIT 1", (tenant_id,), one=True)
    if not plan:
        return None
    snap = store.q("SELECT input_hash FROM fpa_plan_snapshot WHERE tenant_id=%s AND plan_id=%s", (tenant_id, plan["id"]),
                   one=True)
    return {**plan, "input_hash": (snap or {}).get("input_hash")}


def outlook_facts(tenant_id: str, uid: str | None, period: str | None = None) -> list[Fact]:
    """The released outlook's statements for this person: the module, and their FP&A scope — group figures need a
    group-wide scope, an entity's need that entity (TS-P0-01). ``CERTIFIED`` for the published version's pinned input;
    ``STALE`` for a fact projected from another pin of it; one ``PROJECTION_PENDING`` fact (no value) while its
    projection has not been written. A superseded version's facts stay stored and are not served."""
    if not _may_read(tenant_id, uid):
        return []
    from auto_ontology.server.fpa import data, scope as sc  # noqa: PLC0415

    s = sc.of(tenant_id, uid or "")
    if s.empty:
        return []
    h = data.hierarchy(tenant_id)
    plan = released_plan(tenant_id)
    if not plan:
        return []
    outbox.catch_up(tenant_id)  # B-02: the released outlook is certified through the outbox
    rows = store.q("SELECT * FROM brain_fact WHERE tenant_id=%s AND kind='released_outlook' AND source_ref=%s"
                   + (" AND period=%s" if period else "") + " ORDER BY business_object_id",
                   (tenant_id, f"fpa_plan_snapshot:{plan['id']}", period) if period
                   else (tenant_id, f"fpa_plan_snapshot:{plan['id']}"))
    if not rows and s.all and not store.q(
            "SELECT 1 FROM brain_fact WHERE tenant_id=%s AND kind='released_outlook' AND source_ref=%s LIMIT 1",
            (tenant_id, f"fpa_plan_snapshot:{plan['id']}"), one=True):
        # released, but nothing projected yet (its outbox event waits, retries or failed): say so, with no value
        return [Fact(business_object_id=f"outlook:{plan['id']}", kind="released_outlook", metric_id="outlook",
                     entity_id="group", period=period or "", unit="", certified_value=None,
                     source_version=plan.get("input_hash") or "", as_of=None, certification="PROJECTION_PENDING",
                     evidence_refs=[f"fpa_plan_snapshot:{plan['id']}"], owner_module=MODULE,
                     data_scope={"entity_id": "group"}, content={"plan": plan["id"], "plan_name": plan["name"]})]
    pin = plan.get("input_hash")
    if pin and any(f["source_version"] == pin for f in rows):
        rows = [f for f in rows if f["source_version"] == pin]
    elif rows:  # re-pinned, the new pin not projected yet: the newest earlier projection, read as stale
        last = max(rows, key=lambda f: f["projected_at"])["source_version"]
        rows = [f for f in rows if f["source_version"] == last]
    out = []
    for f in rows:
        ent = f["entity_id"]
        if (ent == "group" and not s.all) or (ent != "group" and not s.allows(ent, h=h)):
            continue
        current = pin is None or f["source_version"] == pin
        out.append(Fact(business_object_id=f["business_object_id"], kind="released_outlook", metric_id=f["metric_id"],
                        entity_id=ent, period=f["period"], unit=f["unit"], certified_value=float(f["certified_value"]),
                        source_version=f["source_version"], as_of=str(f["projected_at"]),
                        certification="CERTIFIED" if current else "STALE", evidence_refs=[f["source_ref"]],
                        owner_module=f["owner_module"], data_scope={"entity_id": ent},
                        content={**f["content"], **({} if current else {"current_source_version": plan["input_hash"]})},
                        approved_by=f.get("approved_by")))
    return [_typed(x) for x in out]


def fact(tenant_id: str, uid: str | None, business_object_id: str) -> Fact:
    reader = (forecast_facts if business_object_id.startswith("forecast:") else
              outlook_facts if business_object_id.startswith("outlook:") else variance_facts)
    hit = next((f for f in reader(tenant_id, uid) if f.business_object_id == business_object_id), None)
    if hit is None:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No such fact."})
    return hit
