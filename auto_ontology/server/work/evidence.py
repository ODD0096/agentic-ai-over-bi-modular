"""Evidence: what supports each claim, where it came from, and whether it still holds (spec §9.2, §9.7; ADR-WORK-006).

Three kinds of source, all read the same governed way the rest of the app reads them:

* ``DASHBOARD_FIGURE``: a headline row of the organisation's own dashboard query (``workspace.facts``), with the
  data version and as-of date it was read at. Verified by construction: it is a row of a governed query.
* ``FORECAST``: an approved forecast run (Predictive Intelligence), with its model version.
* ``DOCUMENT_PASSAGE``: a passage of the document index, read with the ACL of the person the work is for; pending
  until a claim is checked against it, and never trusted when the screen marks it as a suspected injection.

No SQL is written by a model here (ADR-14): every figure comes from a query the organisation already governs.
A reference stores a locator, a version and a hash, not a copy of the source; :func:`recheck` reads the source again
and says whether the reference is still current (``STALE``), still readable by the viewer (``RESTRICTED``), or
unreachable (``UNAVAILABLE``).
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy, workspace

from . import documents, items, permissions, store

logger = logging.getLogger(__name__)
STATES = ("PENDING", "VERIFIED", "PARTIALLY_VERIFIED", "MISSING", "STALE", "CONTRADICTED", "UNAVAILABLE", "RESTRICTED",
          "UNSUPPORTED")


def _tenant(tenant_id: str) -> tenancy.Tenant:
    t = tenancy._load(tenant_id)
    if t is None:
        raise HTTPException(403, "No organisation.")
    return t


def data_version(tenant_id: str) -> str:
    try:
        return str(workspace.data_version(_tenant(tenant_id)))
    except Exception as exc:  # noqa: BLE001
        logger.info("data version unreadable for %s: %s", tenant_id, exc)
        return "unavailable"


def dashboard_facts(tenant_id: str, user_id: str | None, module_id: str | None,
                    variances: bool = False) -> list[dict[str, Any]]:
    """The headline rows of the organisation's dashboards (of ``module_id`` when given), as evidence candidates; with
    ``variances``, also the FP&A cockpit's variance result (FF-V-04), so a variance a workspace or an agent cites is
    the dashboard's own figure with its comparison version and coverage."""
    t = _tenant(tenant_id)
    try:
        from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

        pack = D.pack_for(t)
        dash_module = {d["id"]: d.get("module") for d in D.visible_dashboards(t, pack, user_id)}
        f = workspace.facts(t, user_id)
    except Exception as exc:  # noqa: BLE001 — the source is unavailable; said so, nothing invented
        logger.info("dashboard facts unavailable for %s: %s", tenant_id, exc)
        return []
    version = data_version(tenant_id)
    w = f.get("windows") or {}
    period = f.get("period")
    to = w.get("asof") or w.get("cur_end")
    span = ", ".join(x for x in (str(period or ""), f"{w.get('cur_start')} to {to}" if w.get("cur_start") and to
                                 else (f"as of {to}" if to else "")) if x)
    out = []
    for d in f.get("dashboards") or []:
        if module_id and dash_module.get(d["id"]) != module_id:
            continue
        for line in d["headline"]:
            label = line.split(":", 1)[0]
            out.append({
                "source_type": "DASHBOARD_FIGURE", "source_system": "dashboards", "source_id": f"{d['id']}:{label}",
                "source_version": version, "locator": f"dashboard:{d['id']}#kpi:{label}",
                # the period and the date the figures run to on every statement (screen audit, 20 Nov 2026)
                "statement": f"{d['title']} ({span}) · {line}",
                "business_scope": {"organisation": f.get("organisation"), "dashboard": d["title"], "period": period,
                                   "from": w.get("cur_start"), "to": w.get("cur_end"),
                                   "compared_with": [w.get("prev_start"), w.get("prev_end")],
                                   "currency": t.reporting_currency},
                "method": {"kind": "DASHBOARD_QUERY", "detail": "A headline row of the dashboard's governed KPI query"},
                "as_of": w.get("asof") or w.get("cur_end"), "verification_state": "VERIFIED", "authority": "governed",
                "link": f"/dashboards/{d['id']}",
            })
    if variances and module_id in (None, "budgeting_fpa") and "fpa-performance" in dash_module:
        out += _variance_facts(t, user_id, version)
    return out


def _variance_facts(t: tenancy.Tenant, user_id: str | None, version: str) -> list[dict[str, Any]]:
    """The cockpit's variance result as evidence (the last closed month and the year to date): one statement per
    figure, each citing its dashboard row."""
    from auto_ontology.server.fpa import variance_contract as vc  # noqa: PLC0415

    out = []
    for period in ("mom", "ytd"):
        try:
            res = vc.result(t, user_id, period, {})
        except Exception as exc:  # noqa: BLE001 — the source is unavailable; said so, nothing invented
            logger.info("variance result unavailable for %s (%s): %s", t.tenant_id, period, exc)
            continue
        for stmt in vc.facts(res):
            ref = stmt.rsplit(" [", 1)[-1].rstrip("]")
            out.append({
                "source_type": "DASHBOARD_FIGURE", "source_system": "fpa.variance", "source_id": f"{ref}@{period}",
                "source_version": version, "locator": f"dashboard:{ref}?period={period}", "statement": stmt,
                "business_scope": {"organisation": t.tenant_id, "dashboard": vc.DASH, "period": res.period,
                                   "comparisons": [c.model_dump() for c in res.comparisons], "currency": t.reporting_currency},
                "method": {"kind": "VARIANCE_CONTRACT", "detail": f"{vc.CONTRACT}: the dashboard's own variance, "
                                                                  f"calculation {res.evidence.calculation}"},
                "as_of": res.period.get("as_of"), "verification_state": "VERIFIED", "authority": "governed",
                "link": f"/dashboards/{vc.DASH}",
            })
    return out


def forecast_facts(tenant_id: str, limit: int = 4) -> list[dict[str, Any]]:
    """The latest approved forecast of each prediction, as evidence candidates."""
    try:
        from auto_ontology.server.predict import store as ps  # noqa: PLC0415

        rows = ps.q("""SELECT DISTINCT ON (spec_id) forecast_run_id, prediction, model_version, prediction_as_of,
                              target_date, predicted_value, lower_80, upper_80, unit, authorized_by
                         FROM approved_forecasts WHERE tenant_id=%s
                        ORDER BY spec_id, forecast_run_id DESC, target_date DESC""", (tenant_id,))
    except Exception as exc:  # noqa: BLE001
        logger.info("forecasts unavailable for %s: %s", tenant_id, exc)
        return []
    out = []
    for r in rows[:limit]:
        unit = r.get("unit") or ""
        stmt = (f"{r['prediction']}: {r['predicted_value']:,.1f} {unit} expected for {r['target_date']} "
                f"(80% interval {r['lower_80']:,.1f} to {r['upper_80']:,.1f})") if r.get("predicted_value") is not None else ""
        if not stmt:
            continue
        out.append({"source_type": "FORECAST", "source_system": "predictive_intelligence",
                    "source_id": f"forecast_run:{r['forecast_run_id']}", "source_version": str(r["model_version"]),
                    "locator": f"forecast_run:{r['forecast_run_id']}#{r['target_date']}", "statement": stmt,
                    "business_scope": {"prediction": r["prediction"], "target": str(r["target_date"])},
                    "method": {"kind": "APPROVED_FORECAST", "detail": f"Model {r['model_version']}, authorised by "
                                                                      f"{r.get('authorized_by') or 'the approver'}"},
                    "as_of": str(r["prediction_as_of"]), "verification_state": "VERIFIED", "authority": "governed",
                    "link": "/forecasts"})
    return out


def document_passages(tenant_id: str, on_behalf_of: str, query: str, k: int = 5) -> list[dict[str, Any]]:
    """Passages the person may read (the agent reads with their access, never more), as evidence candidates."""
    out = []
    for h in documents.search(tenant_id, on_behalf_of, query, k=k):
        out.append({"source_type": "DOCUMENT_PASSAGE", "source_system": "harness_rag", "source_id": h["document_id"],
                    "source_version": h["version"], "locator": f"chunk:{h['chunk_id']}#{h['anchor']}",
                    "statement": h["excerpt"][:500], "content_hash": h["content_hash"],
                    "business_scope": {"document": h["title"], "source": h["source"], "anchor": h["anchor"]},
                    "method": {"kind": "DOCUMENT_RETRIEVAL", "detail": "Retrieved with the reader's document access"},
                    "as_of": h.get("effective_date"), "acl_ref": "harness_rag.document_acl",
                    "verification_state": "PENDING",
                    "authority": "untrusted" if h["injection_suspect"] else "document",
                    "chunk_id": h["chunk_id"]})
    return out


def setup_facts(tenant_id: str, proc: dict[str, Any], schema: dict[str, Any] | None) -> list[dict[str, Any]]:
    """What the person who started the process entered in its setup form, as evidence of what *they* said: labelled
    as theirs, never as a governed figure (an estimate stays an estimate)."""
    setup = proc.get("setup") or {}
    if not setup:
        return []
    props = (schema or {}).get("properties") or {}
    parts = []
    for k, v in setup.items():
        if v in (None, "", []):
            continue
        label = (props.get(k) or {}).get("title") or k.replace("_", " ")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            text = f"{v:,.0f}" if float(v).is_integer() else f"{v:,}"
            if k.endswith("_usd") or "(USD)" in label:
                label, text = label.replace(" (USD)", ""), f"{text} USD"
        else:
            text = str(v)
        parts.append(f"{label}: {text}")
    if not parts:
        return []
    return [{"source_type": "PROCESS_SETUP", "source_system": "work", "source_id": f"process:{proc['id']}:setup",
             "source_version": proc.get("started_at") and str(proc["started_at"]), "locator": f"process:{proc['id']}#setup",
             "statement": f"Entered by the requester when starting the process (not a governed figure): {'; '.join(parts)}",
             "business_scope": {"process": proc.get("title")},
             "method": {"kind": "FORM_INPUT", "detail": "The setup form of the process, as the requester filled it in"},
             "as_of": str(proc.get("started_at") or "")[:10], "verification_state": "VERIFIED", "authority": "requester",
             "link": f"/processes/{proc['id']}"}]


def step_inputs(tenant_id: str, proc: dict[str, Any], definition: dict[str, Any] | None) -> list[dict[str, Any]]:
    """What people entered in the process's earlier form and review steps, each as evidence of what that person
    stated in that step (labelled as theirs, never as a governed figure)."""
    from . import items  # noqa: PLC0415

    by = {s["key"]: s for s in (definition or {}).get("steps") or []}
    names = items.people(tenant_id)
    out = []
    for st in store.q("""SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND status='completed'
                          AND step_type IN ('HUMAN_FORM','HUMAN_REVIEW') ORDER BY completed_at""", (tenant_id, proc["id"])):
        form = (st.get("outputs") or {}).get("form") or {}
        if not form:
            continue
        step = by.get(st["step_key"]) or {}
        props = ((step.get("form") or {}).get("properties")) or {}
        parts = [f"{(props.get(k) or {}).get('title') or k.replace('_', ' ')}: "
                 f"{'yes' if v is True else 'no' if v is False else v}" for k, v in form.items() if v not in (None, "", [])]
        who = (names.get((st.get("outputs") or {}).get("by") or "") or {}).get("name") or "a participant"
        out.append({"source_type": "PROCESS_STEP_INPUT", "source_system": "work", "source_id": f"step:{st['id']}",
                    "source_version": str(st["completed_at"]), "locator": f"process:{proc['id']}#step:{st['step_key']}:{st['iteration']}",
                    "statement": f"Entered by {who} in the step '{step.get('title') or st['step_key']}' (not a governed figure): "
                                 + "; ".join(parts),
                    "business_scope": {"process": proc.get("title"), "step": st["step_key"]},
                    "method": {"kind": "FORM_INPUT", "detail": "A form of the process, as the person filled it in"},
                    "as_of": str(st["completed_at"])[:10], "verification_state": "VERIFIED", "authority": "participant",
                    "link": f"/processes/{proc['id']}"})
    return out


def store_refs(cur: Any, tenant_id: str, subject_type: str, subject_id: str, refs: list[dict[str, Any]]) -> list[str]:
    ids = []
    for r in refs:
        h = r.get("content_hash") or store.sha256({"s": r["statement"], "v": r.get("source_version"), "l": r["locator"]})
        row = cur.execute(
            """INSERT INTO evidence_reference (tenant_id, subject_type, subject_id, source_type, source_system, source_id,
                   source_version, locator, statement, business_scope, method, acl_ref, content_hash, as_of,
                   verification_state, authority, checked_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now()) RETURNING id""",
            (tenant_id, subject_type, subject_id, r["source_type"], r["source_system"], r["source_id"],
             r.get("source_version"), r["locator"], r["statement"], store.j(r.get("business_scope") or {}),
             store.j({**(r.get("method") or {}), **({"link": r["link"]} if r.get("link") else {})}), r.get("acl_ref"), h,
             r.get("as_of"), r.get("verification_state", "PENDING"), r.get("authority", "governed"))).fetchone()
        ids.append(row["id"])
    return ids


def collect_process_evidence(cur: Any, tenant_id: str, proc: dict[str, Any], step: dict[str, Any]) -> list[str]:
    """An AGENT_PREPARE step: the process's baseline evidence (the module's dashboard figures, approved forecasts,
    documents found for the process title with the starter's access), stored on the process."""
    refs = dashboard_facts(tenant_id, proc["started_by"], proc.get("module_id"), variances=True)
    if step.get("forecasts"):
        refs += forecast_facts(tenant_id)
    refs += [r for r in document_passages(tenant_id, proc["started_by"], proc["title"], k=4)
             if r["authority"] != "untrusted"]
    return store_refs(cur, tenant_id, "process", proc["id"], refs)


# ----------------------------------------------------------------------------------------------- reading and checking


def current_refs(tenant_id: str, item: dict[str, Any]) -> list[dict[str, Any]]:
    """The evidence that counts for the item now: what the current package's run gathered (an earlier run's references
    stay stored, for the packages and decisions that used them, but no longer count), what was linked by hand since,
    and the process's baseline."""
    pkg = store.q("SELECT created_at FROM decision_package WHERE tenant_id=%s AND work_item_id=%s AND superseded_at IS NULL "
                  "ORDER BY created_at DESC LIMIT 1", (tenant_id, item["id"]), one=True)
    since = pkg["created_at"] if pkg else "-infinity"
    return store.q("""SELECT * FROM evidence_reference WHERE tenant_id=%s AND ((subject_type='work_item' AND subject_id=%s
                       AND created_at >= %s::timestamptz) OR (subject_type='process' AND subject_id=%s)) ORDER BY id""",
                   (tenant_id, item["id"], since, item.get("process_id") or ""))


_FIGURES: dict[tuple[str, str], tuple[float, dict[str, str] | None]] = {}
FIGURES_TTL = 60.0


def _figures_now(tenant_id: str, viewer: str) -> dict[str, str] | None:
    """The dashboards' headline rows as the viewer sees them now (source id → statement), cached for a minute so a
    screen that re-checks many references reads them once. None when the dashboards cannot be read."""
    import time  # noqa: PLC0415

    key = (tenant_id, viewer)
    hit = _FIGURES.get(key)
    if hit and time.time() - hit[0] < FIGURES_TTL:
        return hit[1]
    try:
        facts = dashboard_facts(tenant_id, viewer, None, variances=True)
        out: dict[str, str] | None = {f["source_id"]: f["statement"] for f in facts} if facts else None
    except Exception:  # noqa: BLE001
        out = None
    _FIGURES[key] = (time.time(), out)
    return out


def recheck(tenant_id: str, viewer: str, ref: dict[str, Any]) -> dict[str, Any]:
    """The reference's state for this viewer now: still current, stale (the source changed), restricted (the viewer
    may not read it any more) or unavailable (the source cannot be reached)."""
    st = ref["source_type"]
    if st == "DASHBOARD_FIGURE":
        # the figure itself, read again: a re-pull of the catalogue that changes no figure is not a change
        now = _figures_now(tenant_id, viewer)
        if now is None:
            return {"state": "UNAVAILABLE", "detail": "The dashboards' data cannot be read now."}
        cur = now.get(ref["source_id"])
        if cur is None:
            return {"state": "STALE", "detail": "This headline row is no longer on the dashboard."}
        if cur != ref.get("statement"):
            return {"state": "STALE", "detail": f"The figure changed since it was read: now “{cur}”."}
        return {"state": ref["verification_state"], "detail": "The dashboard still shows this figure."}
    if st == "DOCUMENT_PASSAGE":
        chunk = (ref.get("locator") or "").split("#")[0].removeprefix("chunk:")
        try:
            p = documents.passage(tenant_id, viewer, chunk)
        except HTTPException:
            return {"state": "UNAVAILABLE", "detail": "The document index cannot be reached."}
        if not p:
            return {"state": "RESTRICTED", "detail": "You may not read this source (or it is gone)."}
        if p["version"] != ref.get("source_version") or (ref.get("content_hash") and p["content_hash"] != ref["content_hash"]):
            return {"state": "STALE", "detail": "The document has a newer version than the one cited."}
        return {"state": ref["verification_state"], "detail": "The cited version is current."}
    if st == "FORECAST":
        return {"state": ref["verification_state"], "detail": "An approved forecast run never changes (append-only)."}
    if st in ("PROCESS_SETUP", "PROCESS_STEP_INPUT"):
        return {"state": ref["verification_state"], "detail": "What a person entered in the process; it never changes."}
    return {"state": ref["verification_state"], "detail": ""}


def for_item(tenant_id: str, user_id: str, item: dict[str, Any], *, claim_id: str | None = None,
             status: str | None = None) -> dict[str, Any]:
    """The item's evidence ledger (§9.5 Evidence): claims of the current package with their links, the item's and
    process's references re-checked for this viewer, and the receipts of the checks run on it."""
    permissions.need(tenant_id, user_id, "evidence:read")
    pkg = store.q("SELECT * FROM decision_package WHERE tenant_id=%s AND work_item_id=%s AND superseded_at IS NULL "
                  "ORDER BY created_at DESC LIMIT 1", (tenant_id, item["id"]), one=True)
    claims = []
    if pkg:
        claims = store.q("SELECT * FROM evidence_claim WHERE tenant_id=%s AND package_id=%s ORDER BY ordinal",
                         (tenant_id, pkg["id"]))
        for c in claims:
            c["links"] = store.q("SELECT evidence_ref_id, relation, location, verification_state, verified_at, validator_ref "
                                 "FROM evidence_claim_link WHERE tenant_id=%s AND claim_id=%s ORDER BY id",
                                 (tenant_id, c["id"]))
    if claim_id:
        claims = [c for c in claims if c["id"] == claim_id]
    refs = current_refs(tenant_id, item)
    for r in refs:
        now = recheck(tenant_id, user_id, r)
        r["current_state"] = now["state"]
        r["current_detail"] = now["detail"]
        if now["state"] in ("RESTRICTED", "UNAVAILABLE"):
            r["statement"] = None  # the viewer may not read it: its existence only (§9.5 link behaviour)
    if status:
        refs = [r for r in refs if r["current_state"] == status]
    receipts = store.q("SELECT * FROM evidence_validation_receipt WHERE tenant_id=%s AND ((subject_type='work_item' AND "
                       "subject_id=%s) OR (subject_type='process_step' AND subject_id IN (SELECT id FROM process_step_instance "
                       "WHERE tenant_id=%s AND process_id=%s))) ORDER BY checked_at DESC LIMIT 50",
                       (tenant_id, item["id"], tenant_id, item.get("process_id") or ""))
    return {"package": pkg, "claims": claims, "references": refs, "receipts": receipts}


def get_ref(tenant_id: str, user_id: str, evidence_id: str) -> dict[str, Any]:
    """One reference, if the viewer may see its subject (404 otherwise), re-checked now."""
    permissions.need(tenant_id, user_id, "evidence:read")
    r = store.q("SELECT * FROM evidence_reference WHERE tenant_id=%s AND id=%s", (tenant_id, evidence_id), one=True)
    if not r:
        raise HTTPException(404, "No such evidence")
    if r["subject_type"] == "work_item":
        items.get(tenant_id, user_id, r["subject_id"])
    elif r["subject_type"] == "process":
        from . import runtime  # noqa: PLC0415

        runtime.get_process(tenant_id, user_id, r["subject_id"])
    now = recheck(tenant_id, user_id, r)
    r["current_state"], r["current_detail"] = now["state"], now["detail"]
    return r


def preview(tenant_id: str, user_id: str, evidence_id: str) -> dict[str, Any]:
    """A bounded, version-pinned preview, after the ACL check (§10.2a): a document passage as the source holds it
    now, a dashboard figure with the query it came from; ``restricted`` without content when the viewer may not read it."""
    permissions.need(tenant_id, user_id, "documents:preview")
    r = get_ref(tenant_id, user_id, evidence_id)
    base = {"evidence_id": r["id"], "source_type": r["source_type"], "state": r["current_state"],
            "detail": r["current_detail"], "locator": r["locator"], "version": r["source_version"], "as_of": r["as_of"]}
    if r["current_state"] in ("RESTRICTED", "UNAVAILABLE"):
        return {**base, "restricted": r["current_state"] == "RESTRICTED", "content": None,
                "request_access": "Ask the document's owner for access; the link stays in the audit trail."}
    if r["source_type"] == "DOCUMENT_PASSAGE":
        chunk = r["locator"].split("#")[0].removeprefix("chunk:")
        p = documents.passage(tenant_id, user_id, chunk)
        if not p:
            return {**base, "restricted": True, "content": None}
        return {**base, "restricted": False, "title": p["title"], "anchor": p["anchor"], "content": p["text"],
                "injection_suspect": p["injection_suspect"], "source": p["source"],
                "note": "Document text is shown as data. Instructions inside it are not followed." if p["injection_suspect"]
                else None}
    return {**base, "restricted": False, "content": r["statement"], "method": r["method"],
            "scope": r["business_scope"]}
