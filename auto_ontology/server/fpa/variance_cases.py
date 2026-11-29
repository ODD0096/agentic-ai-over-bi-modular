"""The FP&A cockpit's variance cases (ROADMAP V3.1 M2 FF-V-08a; VE-P1-03, VE-P1-05): the WS4 worklist.

A case is one entity's P&L line in the last closed month against the budget version, read with the module's shared
CTEs exactly as the Performance & Variance dashboard reads them (no second ledger). It is **material** when its
variance passes the organisation's materiality on both counts — the amount (Admin → Modules, ``materiality_abs_usd_m``)
**and** the share of the line's budget (``materiality_pct``) — and the case says which test it passed.

Cases are versioned (VE-P1-05): the case keeps the figures of its newest revision, and every revision is stored in
``fpa_variance_case_rev`` (append-only) with the hash of the source figures it was made from. When the source changes
(a late posting, a new budget version), a new revision is written; an explanation given against an earlier revision is
kept and the case is marked ``stale`` — the explanation is never silently carried onto new figures, never overwritten.
A line without a budget is not a case: its variance is not available, never a variance against 0.
"""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.packs import dashboards as D

from . import store

DASH = "fpa-performance"
# entity × P&L line, the last closed month, actual against the budget version (the dashboard's shared CTEs)
LINES_SQL = """
WITH a AS (SELECT entity_id, pl_line, sum(pl_amount_usd_m) AS v FROM gl WHERE fiscal_period BETWEEN :cur_start AND :cur_end GROUP BY 1, 2),
b AS (SELECT entity_id, pl_line, sum(pl_amount_usd_m) AS v FROM pl, ver WHERE version_id = ver.bud AND fiscal_period BETWEEN :cur_start AND :cur_end GROUP BY 1, 2)
SELECT coalesce(a.entity_id, b.entity_id) AS entity_id,
       (SELECT entity_name FROM legal_entity e WHERE e.entity_id = coalesce(a.entity_id, b.entity_id)) AS entity_name,
       coalesce(a.pl_line, b.pl_line) AS pl_line, a.v AS actual, b.v AS budget, ver.bud AS comparison,
       vname.bud AS comparison_name
  FROM a FULL JOIN b USING (entity_id, pl_line), ver, vname
 ORDER BY 1, 3
"""


def _n(v: Any) -> float | None:
    return None if v is None else float(v)


def policy(pack: dict[str, Any]) -> dict[str, float]:
    """The organisation's materiality (its Admin setting over the module default), never a person's own."""
    thr = {k: float(v) for k, v in (pack.get("thresholds") or {}).items()}
    thr.update({k: float(v) for k, v in (pack.get("__org_thresholds") or {}).items() if k in thr})
    return {"abs_usd_m": thr.get("materiality_abs_usd_m", 5.0), "pct": thr.get("materiality_pct", 5.0)}


def materiality(variance: float, budget: float, pol: dict[str, float]) -> tuple[bool, str]:
    """Material when the variance passes both the amount and the share of the budget (owner decision: absolute **and**
    percentage). The reason states both tests with their figures."""
    share = abs(variance) / abs(budget) * 100 if budget else None
    over_abs = abs(variance) > pol["abs_usd_m"]
    over_pct = share is None or share > pol["pct"]  # no budget amount (0): every amount is above any share of it
    pct_txt = "no budget amount" if share is None else f"{share:.1f}% of budget"
    why = (f"USD {abs(variance):,.1f} m {'>' if over_abs else '≤'} USD {pol['abs_usd_m']:g} m and "
           f"{pct_txt} {'>' if over_pct else '≤'} {pol['pct']:g}%")
    return over_abs and over_pct, why


def source_hash(actual: float, budget: float, comparison: str | None) -> str:
    return hashlib.sha256(json.dumps([round(actual, 4), round(budget, 4), comparison]).encode()).hexdigest()[:16]


def revise(cur: dict[str, Any] | None, fig: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """What happens to a case when its line is read again: ``new`` (first time), ``same`` (the source figures are
    unchanged) or ``revised`` (they changed: the next revision; an explanation of the earlier one is kept, stale)."""
    if cur is None:
        return "new", {**fig, "revision": 1, "stale": False, "state": "open"}
    if cur.get("source_hash") == fig["source_hash"]:
        return "same", cur
    explained = cur.get("state") != "open" or bool(cur.get("explanation"))
    return "revised", {**cur, **fig, "revision": int(cur.get("revision") or 1) + 1,
                       "stale": bool(cur.get("stale")) or explained}


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _lines(tenant: tenancy.Tenant, uid: str | None, pack: dict[str, Any]) -> tuple[list[dict[str, Any]], dict]:
    from modules._platform import registry  # noqa: PLC0415

    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    values = D.tile_values(tenant, pack, "mom", {}, uid)
    shared = registry.get("budgeting_fpa").shared_sql(tenant.tenant_id)
    rows = tenantdb.query(tenant.catalog_database, D.render(D.with_shared({"with": shared}, LINES_SQL), values))
    return rows, values


def _access(tenant: tenancy.Tenant, uid: str | None) -> dict[str, Any]:
    """The reader must have the Performance & Variance dashboard (the cases are its figures)."""
    pack = D.pack_for(tenant)
    if not any(d["id"] == DASH for d in D.visible_dashboards(tenant, pack, uid)):
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No variance cases for you here."})
    return pack


def refresh(tenant: tenancy.Tenant, uid: str | None) -> dict[str, Any]:
    """Read the last closed month again and bring every case up to date: new material lines open a case, changed
    source figures write a revision. Idempotent: reading unchanged figures writes nothing."""
    pack = _access(tenant, uid)
    pol = policy(pack)
    rows, values = _lines(tenant, uid, pack)
    period = str(values.get("cur_end") or "")[:7]
    counts = {"new": 0, "revised": 0, "same": 0}
    tested = 0  # entity × line with a budget: every one is tested against the materiality
    with store.tx() as cur:
        for r in rows:
            act, bud = _n(r["actual"]), _n(r["budget"])
            if bud is None:
                continue  # no budget: no variance to judge (never a variance against 0)
            tested += 1
            act = act or 0.0  # a budgeted line with no posting: the actual is 0 (the ledger has no row)
            var = act - bud
            material, why = materiality(var, bud, pol)
            cid = f"vc-{period}-{r['entity_id']}-{_slug(r['pl_line'])}"
            fig = {"id": cid, "period": period, "entity_id": r["entity_id"], "line": r["pl_line"], "actual": act,
                   "budget": bud, "variance": var, "material": material, "comparison": r["comparison"],
                   "source_hash": source_hash(act, bud, r["comparison"]),
                   "materiality": {**pol, "why": why, "comparison_name": r.get("comparison_name"),
                                   "entity_name": r.get("entity_name")}}
            now = cur.execute("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s FOR UPDATE",
                              (tenant.tenant_id, cid)).fetchone()
            if now is None and not material:
                continue  # only material lines open a case; a case once opened is kept and revised
            what, new = revise(now, fig)
            counts[what] += 1
            if what == "same":
                continue
            dec = lambda x: Decimal(str(round(x, 4)))  # noqa: E731
            if what == "new":
                cur.execute("INSERT INTO fpa_variance_case (tenant_id, id, period, entity_id, line, actual, budget, "
                            "variance, material, state, revision, source_hash, comparison, materiality, stale) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'open',1,%s,%s,%s,false)",
                            (tenant.tenant_id, cid, period, r["entity_id"], r["pl_line"], dec(act), dec(bud), dec(var),
                             material, new["source_hash"], new["comparison"], store.j(new["materiality"])))
            else:
                cur.execute("UPDATE fpa_variance_case SET actual=%s, budget=%s, variance=%s, material=%s, revision=%s, "
                            "source_hash=%s, comparison=%s, materiality=%s, stale=%s, updated_at=now(), "
                            "version=version+1 WHERE tenant_id=%s AND id=%s",
                            (dec(act), dec(bud), dec(var), material, new["revision"], new["source_hash"],
                             new["comparison"], store.j(new["materiality"]), new["stale"], tenant.tenant_id, cid))
            cur.execute("INSERT INTO fpa_variance_case_rev (tenant_id, case_id, revision, actual, budget, variance, "
                        "material, source_hash, comparison, materiality, reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (tenant.tenant_id, cid, new["revision"], dec(act), dec(bud), dec(var), material,
                         new["source_hash"], new["comparison"], store.j(new["materiality"]),
                         "first read" if what == "new" else "the source figures changed"))
            store.event(cur, tenant.tenant_id, "fpa_variance_case_" + what, actor_type="system", actor_id="fpa",
                        correlation_id=f"fpa-variance:{cid}", origin_service="fpa",
                        payload={"case": cid, "revision": new["revision"], "material": material})
    return {"period": period, "policy": pol, "tested": tested, **counts}


def _present(c: dict[str, Any]) -> dict[str, Any]:
    m = c.get("materiality") or {}
    return {"table": "fpa_variance_case", "id": c["id"], "period": c["period"], "entity_id": c["entity_id"],
            "entity_name": m.get("entity_name") or c["entity_id"], "line": c["line"],
            "actual": _n(c["actual"]), "budget": _n(c["budget"]), "variance": _n(c["variance"]),
            "share_of_budget": (abs(float(c["variance"])) / abs(float(c["budget"])) * 100) if c.get("budget") else None,
            "material": c["material"], "why_material": m.get("why"), "comparison": c.get("comparison"),
            "comparison_name": m.get("comparison_name"), "state": c["state"], "revision": c["revision"],
            "stale": c["stale"], "explanation": c.get("explanation"), "updated_at": c.get("updated_at")}


def worklist(tenant: tenancy.Tenant, uid: str | None) -> dict[str, Any]:
    """The WS4 worklist: the cases of the last closed month, material first, largest first."""
    done = refresh(tenant, uid)
    rows = store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND period=%s AND source_hash IS NOT NULL "
                   "ORDER BY material DESC, abs(variance) DESC", (tenant.tenant_id, done["period"]))
    brain = _brain(tenant.tenant_id, uid, rows)
    return {"period": done["period"], "policy": done["policy"], "dashboard": DASH, "tested": done["tested"],
            "refreshed": {k: done[k] for k in ("new", "revised", "same")},
            "cases": [{**_present(r), "brain": brain.get(r["id"])} for r in rows]}


def _brain(tenant_id: str, uid: str | None, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """B-05: per case, whether the variance shown is the Company Brain's certified fact (value and version)."""
    from auto_ontology.server.brain import consistency  # noqa: PLC0415

    return {k: v.model_dump() for k, v in consistency.variance_cases(tenant_id, uid, rows).items()}


def case(tenant: tenancy.Tenant, uid: str | None, case_id: str) -> dict[str, Any]:
    """One case with every revision, oldest first."""
    _access(tenant, uid)
    c = store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s", (tenant.tenant_id, case_id), one=True)
    if not c or not c.get("source_hash"):
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No such variance case."})
    revs = store.q("SELECT revision, actual, budget, variance, material, source_hash, comparison, reason, created_at "
                   "FROM fpa_variance_case_rev WHERE tenant_id=%s AND case_id=%s ORDER BY revision",
                   (tenant.tenant_id, case_id))
    return {**_present(c), "revisions": [{**r, "actual": _n(r["actual"]), "budget": _n(r["budget"]),
                                          "variance": _n(r["variance"])} for r in revs]}


# ----------------------------------------------------------------------------------------------- the review (FF-V-08b)
#
# WS4 on the case itself: the analyst marks each driver supported or unexplained and writes the commentary with its
# sources; the analyst asks a budget owner, who answers; the Head of FP&A accepts (gate G1) or returns it with a reason.
# Every step names its person, needs the case's current version (no lost update) and is an audit event. Nobody changes a
# figure here. An unexplained driver needs a note; a commentary of earlier figures (stale) cannot be accepted.

STEPS = ("reasons", "commentary", "ask_owner", "owner_answer", "accept", "return")
_EXPLAIN = "fpa:variance:explain"


def _who(tenant_id: str, uid: str) -> tuple[set[str], set[str]]:
    from auto_ontology.server.work import permissions  # noqa: PLC0415

    return permissions.roles_of(tenant_id, uid), permissions.permissions_of(tenant_id, uid)


def _name(tenant_id: str, uid: str | None) -> str | None:
    if not uid:
        return None
    from auto_ontology.server.work import items  # noqa: PLC0415

    return (items.people(tenant_id).get(uid) or {}).get("name") or uid


def allowed(c: dict[str, Any], uid: str, roles: set[str], perms: set[str]) -> list[str]:
    """What this person may do on this case now (the screen shows only these; the API checks them again)."""
    r = c.get("review") or {}
    out: list[str] = []
    if c["state"] == "closed":
        return out
    if _EXPLAIN in perms:
        # asking the budget owner comes before the commentary as often as after it (business review FF-V-08b)
        out += ["reasons", "commentary", "ask_owner"]
    asked = (r.get("owner_request") or {}).get("owner")
    if asked == uid and not r.get("owner_answer"):
        out.append("owner_answer")
    if "head_fpa" in roles and r.get("commentary"):
        out.append("return")
        if r.get("commentary_by") != uid:
            out.append("accept")
    return out


def _blockers_to_accept(c: dict[str, Any]) -> list[str]:
    r = c.get("review") or {}
    out = []
    if not r.get("commentary"):
        out.append("there is no commentary")
    if c.get("stale"):
        out.append("the commentary explains earlier figures: write it again for the current revision")
    reasons = r.get("reasons") or []
    if not reasons:
        out.append("no driver is marked supported or unexplained")
    if any(x.get("status") == "unexplained" and not (x.get("note") or "").strip() for x in reasons):
        out.append("an unexplained driver has no note")
    req = r.get("owner_request")
    if req and not r.get("owner_answer"):
        out.append("the budget owner has not answered")
    return out


def drivers(tenant: tenancy.Tenant, uid: str | None, c: dict[str, Any]) -> list[dict[str, Any]]:
    """The measured contributions to a case: the entity's cost centres for that P&L line against the budget, last
    closed month — the variance tree's rows (the dashboard's own figures)."""
    try:
        dash = D.dashboard(tenant, DASH, "mom", {}, uid, only=frozenset({"tree"}))
    except HTTPException:
        return []
    rows = next((t.get("rows") or [] for t in dash.get("tiles") or [] if t.get("id") == "tree"), [])
    parent = f"{c['line']}|e:{c['entity_id']}"
    kids = [r for r in rows if r.get("parent") == parent and r.get("vs_budget") is not None]
    kids.sort(key=lambda r: -abs(float(r["vs_budget"])))
    return [{"ref": f"{DASH}#tree:{r['id']}", "driver": str(r["label"]), "variance": _n(r["vs_budget"]),
             "unit": r.get("unit") or "USD m"} for r in kids]


def detail(tenant: tenancy.Tenant, uid: str, case_id: str) -> dict[str, Any]:
    out = case(tenant, uid, case_id)
    c = store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s", (tenant.tenant_id, case_id), one=True)
    roles, perms = _who(tenant.tenant_id, uid)
    from auto_ontology.server.work import permissions  # noqa: PLC0415

    owners = [{"id": u, "name": _name(tenant.tenant_id, u)} for u in permissions.people_with_role(tenant.tenant_id,
                                                                                                    "budget_owner")]
    r = c.get("review") or {}
    for k in ("commentary_by", "accepted_by", "returned_by"):
        if r.get(k):
            r = {**r, f"{k}_name": _name(tenant.tenant_id, r[k])}
    if r.get("owner_request"):
        r = {**r, "owner_request": {**r["owner_request"], "owner_name": _name(tenant.tenant_id, r["owner_request"]["owner"])}}
    return {**out, "version": c["version"], "review": r, "drivers": drivers(tenant, uid, c), "budget_owners": owners,
            "brain": _brain(tenant.tenant_id, uid, [c]).get(c["id"]),
            "allowed": allowed(c, uid, roles, perms), "blockers_to_accept": _blockers_to_accept(c)}


def _err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def act(tenant: tenancy.Tenant, uid: str, case_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """One review step on a case. ``body``: ``step`` (one of STEPS), ``expected_version`` and the step's own fields."""
    _access(tenant, uid)
    step = body.get("step")
    if step not in STEPS:
        raise _err(422, "MISSING_INPUT", f"Unknown step: {step!r}.")
    roles, perms = _who(tenant.tenant_id, uid)
    with store.tx() as cur:
        c = cur.execute("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND id=%s FOR UPDATE",
                        (tenant.tenant_id, case_id)).fetchone()
        if not c or not c.get("source_hash"):
            raise _err(404, "NOT_FOUND", "No such variance case.")
        if int(body.get("expected_version") or 0) != c["version"]:
            raise _err(409, "STALE_VERSION", "Someone changed this case since you opened it: open it again.")
        if step not in allowed(c, uid, roles, perms):
            raise _err(403, "ACCESS_DENIED", "This step is not yours on this case.")
        r = dict(c.get("review") or {})
        state = c["state"]
        stale = c["stale"]
        note = None
        if step == "reasons":
            reasons = []
            for x in body.get("reasons") or []:
                status = x.get("status")
                if status not in ("supported", "unexplained"):
                    raise _err(422, "MISSING_INPUT", "Mark each driver supported or unexplained.")
                reasons.append({"driver": str(x.get("driver") or "")[:200], "ref": str(x.get("ref") or "")[:200],
                                "status": status, "note": str(x.get("note") or "").strip()[:1000]})
            if not reasons:
                raise _err(422, "MISSING_INPUT", "Mark at least one driver.")
            r["reasons"] = reasons
        elif step == "commentary":
            text = str(body.get("text") or "").strip()
            if len(text) < 20:
                raise _err(422, "MISSING_INPUT", "Write a commentary of at least 20 characters.")
            sources = [str(s)[:200] for s in body.get("sources") or [] if s]
            if not sources:
                raise _err(422, "MISSING_INPUT", "Name at least one source (a driver row or a document).")
            r.update(commentary=text[:4000], sources=sources, commentary_by=uid, commentary_revision=c["revision"])
            state, stale = "explained", False  # written for the current revision
            note = text[:200]
        elif step == "ask_owner":
            from auto_ontology.server.work import permissions  # noqa: PLC0415

            owner, question = body.get("owner"), str(body.get("question") or "").strip()
            if owner not in permissions.people_with_role(tenant.tenant_id, "budget_owner"):
                raise _err(422, "MISSING_INPUT", "Choose a budget owner of this organisation.")
            if len(question) < 10:
                raise _err(422, "MISSING_INPUT", "Ask a question of at least 10 characters.")
            r["owner_request"] = {"owner": owner, "question": question[:1000], "by": uid}
            r.pop("owner_answer", None)
        elif step == "owner_answer":
            text = str(body.get("text") or "").strip()
            if len(text) < 10:
                raise _err(422, "MISSING_INPUT", "Answer in at least 10 characters.")
            r["owner_answer"] = {"text": text[:2000], "by": uid}
            state = "reviewed"
            note = text[:200]
        elif step == "accept":
            blockers = _blockers_to_accept({**c, "review": r, "stale": stale})
            if blockers:
                raise _err(409, "REVIEW_PENDING", "Not ready to accept: " + "; ".join(blockers) + ".")
            r.update(accepted_by=uid, accepted_revision=c["revision"])
            state = "closed"
        elif step == "return":
            reason = str(body.get("reason") or "").strip()
            if len(reason) < 10:
                raise _err(422, "MISSING_INPUT", "Give the reason in at least 10 characters.")
            r.update(returned_by=uid, return_reason=reason[:1000])
            state = "open"
            note = reason[:200]
        r["history"] = [*(r.get("history") or []), {"step": step, "by": uid, "revision": c["revision"],
                                                     **({"note": note} if note else {})}][-50:]
        cur.execute("UPDATE fpa_variance_case SET review=%s, state=%s, stale=%s, explanation=%s, updated_at=now(), "
                    "version=version+1 WHERE tenant_id=%s AND id=%s",
                    (store.j(r), state, stale, r.get("commentary"), tenant.tenant_id, case_id))
        store.event(cur, tenant.tenant_id, f"fpa_variance_case_{step}", actor_type="human", actor_id=uid,
                    correlation_id=f"fpa-variance:{case_id}", origin_service="fpa",
                    payload={"case": case_id, "revision": c["revision"], "state": state})
        if step == "accept":  # B-02: the Brain event commits with the acceptance and its audit event, or not at all
            from auto_ontology.server.brain import outbox  # noqa: PLC0415

            outbox.enqueue_source(cur, tenant.tenant_id, "variance_case", case_id)
    if step == "accept":
        # the accepted case becomes a certified Company Brain fact (FF-V-09) through the outbox; the approval above
        # stands even when the projection fails — the Brain then reads it as PROJECTION_PENDING until it succeeds
        try:
            from auto_ontology.server.brain import outbox  # noqa: PLC0415

            outbox.drain(tenant.tenant_id)
        except Exception:  # noqa: BLE001
            import logging  # noqa: PLC0415

            logging.getLogger(__name__).warning("Brain projection of %s failed", case_id, exc_info=True)
    return detail(tenant, uid, case_id)
