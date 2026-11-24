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
- **Access before existence.** A person without the owning module sees no fact, no count and no title: an empty list,
  and 404 for a fact asked for by id.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel

from auto_ontology.server.fpa import store

Certification = Literal["CERTIFIED", "STALE", "PROJECTION_PENDING"]
MODULE = "budgeting_fpa"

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
    with store.tx() as cur:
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
    _ensure()
    cases = store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND source_hash IS NOT NULL"
                    + (" AND period=%s" if period else "") + " AND (review ? 'accepted_by')",
                    (tenant_id, period) if period else (tenant_id,))
    facts = {f["business_object_id"]: f for f in store.q(
        "SELECT DISTINCT ON (business_object_id) * FROM brain_fact WHERE tenant_id=%s AND kind='variance_case' "
        "ORDER BY business_object_id, projected_at DESC", (tenant_id,))}
    out: list[Fact] = []
    for c in cases:
        bid = f"variance:{c['id']}"
        f = facts.get(bid)
        if f is None:
            accepted_now = c["state"] == "closed" and (c.get("review") or {}).get("accepted_revision") == c["revision"]
            if not accepted_now:
                continue  # accepted once, revised since and not accepted again: nothing certified to show
            if project_variance_case(tenant_id, c["id"]):  # a projection that failed at G1 is written now (idempotent)
                f = store.q("SELECT * FROM brain_fact WHERE tenant_id=%s AND business_object_id=%s "
                            "ORDER BY projected_at DESC LIMIT 1", (tenant_id, bid), one=True)
        if f is None:
            out.append(Fact(business_object_id=bid, kind="variance_case", metric_id=f"variance_vs_budget:{c['line']}",
                            entity_id=c["entity_id"], period=c["period"], unit="USD m", certified_value=None,
                            source_version=c["source_hash"], as_of=None, certification="PROJECTION_PENDING",
                            evidence_refs=[f"fpa_variance_case:{c['id']}@r{c['revision']}"], owner_module=MODULE,
                            data_scope={"entity_id": c["entity_id"]}, content={}))
            continue
        current = f["source_version"] == c["source_hash"] and c["state"] == "closed"
        content = {**f["content"], **({} if current else {"current_source_version": c["source_hash"],
                                                          "current_revision": c["revision"],
                                                          "current_value": float(c["variance"])})}
        out.append(Fact(business_object_id=bid, kind="variance_case", metric_id=f["metric_id"], entity_id=f["entity_id"],
                        period=f["period"], unit=f["unit"], certified_value=float(f["certified_value"]),
                        source_version=f["source_version"], as_of=str(f["projected_at"]),
                        certification="CERTIFIED" if current else "STALE", evidence_refs=[f["source_ref"]],
                        owner_module=f["owner_module"], data_scope={"entity_id": f["entity_id"]}, content=content))
    return out


def fact(tenant_id: str, uid: str | None, business_object_id: str) -> Fact:
    hit = next((f for f in variance_facts(tenant_id, uid) if f.business_object_id == business_object_id), None)
    if hit is None:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No such fact."})
    return hit
