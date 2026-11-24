"""Peer Benchmarking service (spec v2.0 D5, K, W07; ADR-FPA-008).

Two separate peer sets per organisation, never pooled: the REAL one — facts extracted from US SEC EDGAR XBRL filings
(``modules/budgeting_fpa/peers/fixtures/sec_real``), each with its issuer, filing (accession number), tag, period and
vintage, status *not reviewed* until a person confirms it — and a SYNTHETIC fixture set of fictional companies for
screens and tests, labelled as such everywhere. Ratios are computed deterministically by ``peers.compute`` (N/A when
an input is missing, never 0); percentiles only with enough valid peers (Admin setting, default 3). An official
benchmark uses reviewed facts only; a published snapshot is frozen with its hash and turns *stale* when a fact it used
changes (an amended filing), while the old snapshot stays reproducible.

A real peer is stored and shown under a letter (``Peer A`` …), never its name, ticker, CIK or companyfacts URL
(``peers.anonymise``; owner decision 12 Nov 2026). The fixtures keep the identity as SEC returned it, which is the key;
the facts keep their accession numbers and tags, so every figure still traces to its filing.

The organisation's own KPIs come from its warehouse actuals (closed fiscal years), computed with the same formulas;
operating cash flow is not in the FP&A data contract, so cash conversion is N/A for the own company.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from modules.budgeting_fpa.peers import anonymise as PA
from modules.budgeting_fpa.peers import catalog as PC
from modules.budgeting_fpa.peers import compute as PX
from modules.budgeting_fpa.peers import normalize as PN

from . import data, scope as sc, settings, store

FIXTURES = Path(__file__).resolve().parents[3] / "modules" / "budgeting_fpa" / "peers" / "fixtures"


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def _sector(tenant_id: str) -> str | None:
    t = sc.tenant_of(tenant_id)
    return (t.profile or {}).get("sector")


# ----------------------------------------------------------------------------------------------- loading fixtures


def _load_docs(sector: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    real = []
    for p in sorted((FIXTURES / "sec_real").glob("*.json")):
        if p.name == "manifest.json":
            continue
        d = json.loads(p.read_text())
        if (d.get("company") or {}).get("sector") == sector:
            real.append({**d, "company": PA.company(d["company"]), "source": PA.source(d.get("source"))})
    syn_all = json.loads((FIXTURES / "synthetic_peers.json").read_text())
    syn = [c for c in syn_all.get("companies") or [] if (c.get("company") or {}).get("sector") == sector]
    return real, syn


def seed(tenant_id: str, actor: str) -> dict[str, Any]:
    """Load the sector's real and synthetic peer sets into the organisation (idempotent; reviews are kept)."""
    sector = _sector(tenant_id)
    if not sector:
        return {"loaded": 0, "detail": "The organisation has no sector in its profile."}
    real, syn = _load_docs(sector)
    n = 0
    with store.tx() as cur:
        for synthetic, docs in ((False, real), (True, syn)):
            members = []
            for d in docs:
                c = d["company"]
                cur.execute("INSERT INTO fpa_peer_company (tenant_id, id, name, ticker, cik, sector, subsector, country, "
                            "fiscal_year_end, synthetic, source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                            "ON CONFLICT (tenant_id, id) DO UPDATE SET name=EXCLUDED.name, ticker=EXCLUDED.ticker, "
                            "cik=EXCLUDED.cik, source=EXCLUDED.source",
                            (tenant_id, c["company_id"], c.get("issuer_name") or c.get("name"), c.get("ticker"), c.get("cik"),
                             c.get("sector"), c.get("subsector"), "US" if not synthetic else None, c.get("fiscal_year_end"),
                             synthetic, store.j({**(d.get("source") or {}), "notes": c.get("review_notes") or c.get("notes") or []})))
                for i, f in enumerate(d.get("facts") or []):
                    fid = f.get("fixture_id") or f"{c['company_id']}:{f['concept']}:{f.get('accn') or '-'}:{f['end']}:{i}"
                    cur.execute("INSERT INTO fpa_peer_fact (tenant_id, id, company_id, fiscal_year, concept, tag, value, unit, "
                                "period_start, period_end, accn, form, filed, vintage, source_url, response_sha256, "
                                "extraction_status, review_status, synthetic) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"
                                "%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, id) DO UPDATE SET source_url=EXCLUDED.source_url",
                                (tenant_id, fid, c["company_id"], f.get("fiscal_year") or f.get("fy") or 0,
                                 ",".join(f.get("canonical_concepts") or []), f"{f.get('taxonomy')}:{f['concept']}", f.get("value"),
                                 f.get("unit"), f.get("start"), f.get("end"), f.get("accn"), f.get("form"), f.get("filed"),
                                 1, None if not synthetic else (d.get("source") or {}).get("document_url"),
                                 (d.get("source") or {}).get("document_hash"),
                                 f.get("extraction_status") or d.get("extraction_status"),
                                 "synthetic_fixture" if synthetic else "not_reviewed", synthetic))
                    n += 1
                members.append({"company_id": c["company_id"], "included": True, "note": "; ".join(c.get("review_notes") or [])})
            if docs:
                bid = f"bk-{'syn' if synthetic else 'sec'}-{sector}"
                name = (f"Synthetic {sector.replace('_', ' ')} peers (fictional, fixture)" if synthetic
                        else f"US {sector.replace('_', ' ')} peers (SEC EDGAR filings)")
                cur.execute("INSERT INTO fpa_peer_basket (tenant_id, id, name, sector, synthetic, members, status, created_by) "
                            "VALUES (%s,%s,%s,%s,%s,%s,'draft',%s) ON CONFLICT (tenant_id, id) DO NOTHING",
                            (tenant_id, bid, name, sector, synthetic, store.j(members), actor))
                if not synthetic:  # a basket seeded before the letters: its notes may still name a company
                    b = store.row(cur.execute("SELECT members FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s",
                                              (tenant_id, bid)).fetchone())
                    scrubbed = [{**m, "note": PA.scrub(m.get("note"))} for m in b["members"]]
                    if scrubbed != b["members"]:
                        cur.execute("UPDATE fpa_peer_basket SET members=%s WHERE tenant_id=%s AND id=%s",
                                    (store.j(scrubbed), tenant_id, bid))
    return {"loaded": n, "sector": sector, "real": len(real), "synthetic": len(syn)}


# ----------------------------------------------------------------------------------------------- computing


def _company_row(c: dict[str, Any]) -> dict[str, Any]:
    """A stored peer company as it may leave the service: a real one under its letter, also when it was seeded
    before the letters."""
    if c["synthetic"] or PA.alias(c["id"]) is None:
        return c
    src = PA.source(c.get("source"))
    if src.get("notes"):
        src["notes"] = [PA.scrub(n) for n in src["notes"]]
    return {**c, "name": PA.alias(c["id"]), "ticker": None, "cik": None, "source": src}


def _docs(tenant_id: str, company_ids: list[str]) -> list[dict[str, Any]]:
    """Fixture-shaped documents from the stored facts, with the review state people gave them."""
    out = []
    for c in map(_company_row, store.q("SELECT * FROM fpa_peer_company WHERE tenant_id=%s AND id = ANY(%s) ORDER BY id",
                                       (tenant_id, company_ids))):
        fs = store.q("SELECT * FROM fpa_peer_fact WHERE tenant_id=%s AND company_id=%s ORDER BY id", (tenant_id, c["id"]))
        reviewed = bool(fs) and all(f["review_status"] == "confirmed" for f in fs)
        facts = [{"taxonomy": (f["tag"] or ":").split(":")[0], "concept": (f["tag"] or ":").split(":", 1)[1],
                  "unit": f["unit"], "value": f["value"], "start": f["period_start"], "end": f["period_end"],
                  "fy": f["fiscal_year"], "fp": "FY", "form": f["form"], "filed": f["filed"], "accn": f["accn"],
                  "frame": None, "period_type": "duration" if f["period_start"] else "instant",
                  "fiscal_year": f["fiscal_year"], "canonical_concepts": [x for x in (f["concept"] or "").split(",") if x],
                  "synthetic": f["synthetic"]} for f in fs]
        out.append({"synthetic": c["synthetic"],
                    "review_status": "synthetic_fixture" if c["synthetic"] else ("reviewed" if reviewed else "not_reviewed"),
                    "extraction_status": "generated_synthetic" if c["synthetic"] else "extracted_xbrl",
                    "company": {"company_id": c["id"], "name": c["name"], "issuer_name": c["name"], "ticker": c["ticker"],
                                "cik": c["cik"], "sector": c["sector"], "fiscal_year_end": c["fiscal_year_end"],
                                "synthetic": c["synthetic"]},
                    "source": {k: v for k, v in (c["source"] or {}).items() if k != "notes"}, "facts": facts})
    return out


def _sum(rows: list[dict[str, Any]], period_prefix: str, lines: tuple[str, ...]) -> float:
    return sum(float(r["amount"]) for r in rows if str(r["period"]).startswith(period_prefix) and r["line"] in lines)


def own_kpis(tenant_id: str, fiscal_year: int) -> dict[str, dict[str, Any]]:
    """The organisation's own KPIs for a closed fiscal year, from its warehouse actuals (same formulas as peers)."""
    pl = data.read(tenant_id, "pl_actual")
    bs = data.read(tenant_id, "bs_balance")
    fy, prev = str(fiscal_year), str(fiscal_year - 1)

    def bal(period: str, lines: tuple[str, ...]) -> float | None:
        rows = [r for r in bs if r["period"] == period and r["line"] in lines]
        return sum(float(r["balance"]) for r in rows) if rows else None

    rev, rev_prev = _sum(pl, fy, ("revenue",)), _sum(pl, prev, ("revenue",))
    cogs = -_sum(pl, fy, ("cogs",))
    ebitda = _sum(pl, fy, ("revenue", "cogs", "personnel", "other_opex"))
    ebit = ebitda + _sum(pl, fy, ("depreciation",))
    end, start = f"{fy}-12", f"{prev}-12"
    avg = lambda lines: (None if bal(end, lines) is None or bal(start, lines) is None  # noqa: E731
                         else (bal(end, lines) + bal(start, lines)) / 2)
    debt = bal(end, ("debt", "facility"))
    cash = bal(end, ("cash",))
    ppe_end, ppe_start = bal(end, ("ppe",)), bal(start, ("ppe",))
    capex = None if ppe_end is None or ppe_start is None else ppe_end - ppe_start - _sum(pl, fy, ("depreciation",))
    cap_emp = avg(("equity", "debt", "facility"))
    out: dict[str, dict[str, Any]] = {}

    def put(mid: str, num: float | None, den: float | None, mult: float = 1.0, why: str | None = None) -> None:
        if why or num is None or den is None or den == 0:
            out[mid] = {"value": None, "status": "not_available", "reason": why or "an input is missing or zero"}
        else:
            out[mid] = {"value": num / den * mult, "status": "ok", "reason": None}

    has_months = len({r["period"] for r in pl if str(r["period"]).startswith(fy)}) == 12
    if not has_months:
        return {m.metric_id: {"value": None, "status": "not_available", "reason": f"{fy} is not a full closed year"}
                for m in PC.CORE_KPIS}
    put("revenue_growth", rev - rev_prev, rev_prev, why=None if rev_prev else f"no revenue in {prev}")
    put("operating_margin", ebit, rev)
    put("ebitda_margin", ebitda, rev)
    put("roce", ebit, cap_emp)
    put("capex_intensity", capex, rev)
    put("cfo_conversion", None, None, why="operating cash flow is not in the FP&A data contract")
    put("net_debt_to_ebitda", None if debt is None or cash is None else debt - cash, ebitda)
    put("dso", avg(("ar",)), rev, 365.0)
    put("dpo", avg(("ap",)), cogs or None, 365.0)
    put("dio", avg(("inventory",)), cogs or None, 365.0)
    return out


def sees_fixtures(viewer: sc.Scope | None) -> bool:
    """The synthetic fixture baskets are for screens and tests: only an administrator (``fpa:configure``) sees them; a
    business seat sees the real peer set only. ``None`` is a system caller (tiles, seed, tests) and sees everything."""
    return viewer is None or viewer.can("fpa:configure")


def benchmark(tenant_id: str, basket_id: str, *, reviewed_only: bool = False, fiscal_year: int | None = None,
              viewer: sc.Scope | None = None) -> dict[str, Any]:
    b = store.q("SELECT * FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s", (tenant_id, basket_id), one=True)
    if not b or (b["synthetic"] and not sees_fixtures(viewer)):
        raise _err(404, "NOT_FOUND", "No such peer basket.")
    cfg = settings.model(tenant_id).peer_benchmarking
    ids = [m["company_id"] for m in b["members"] if m.get("included")]
    docs = _docs(tenant_id, ids)
    rows: list[dict[str, Any]] = []
    years: set[int] = set()
    for d in docs:
        nc = PN.normalize_fixture(d)
        years |= set(nc.fiscal_years)
        rows += PX.compute_company_kpis(nc)
    cut = data.cutoff(tenant_id)
    own_fy_default = int(cut[:4]) - 1 if cut else None
    fy = fiscal_year or (max(y for y in years if own_fy_default is None or y <= own_fy_default) if years else None)
    own = own_kpis(tenant_id, fy) if fy else {}
    detail = {(r["company_id"], r["metric_id"], r["fiscal_year"]): r for r in rows}

    def enrich(x: dict[str, Any], mid: str) -> dict[str, Any]:
        r = detail.get((x["company_id"], mid, fy)) or {}
        return {**x, "filing_ids": r.get("filing_ids"), "tags": (r.get("source") or {}).get("xbrl_concept_or_page"),
                "numerator": r.get("numerator"), "denominator": r.get("denominator"),
                "period_end": r.get("period_end"), "comparability_flags": r.get("comparability_flags"),
                "document_url": None if PA.alias(x["company_id"]) else (r.get("source") or {}).get("document_url")}

    kpis = []
    for m in PC.CORE_KPIS:
        o = own.get(m.metric_id) or {}
        r = PX.own_vs_peers(o.get("value"), m.metric_id, fy, rows, min_valid_peers=cfg.min_valid_peers_for_percentile,
                            require_reviewed=reviewed_only)
        r["included"] = [enrich(x, m.metric_id) for x in r["included"]]
        st = r["statistics"]
        kpis.append({"metric_id": m.metric_id, "name": m.name, "unit": m.unit, "formula": m.formula_text,
                     "definition_version": m.definition_version,
                     "comparability_controls": list(m.comparability_controls),
                     "non_gaap": m.non_gaap, "non_gaap_label": m.non_gaap_label,
                     "favourable_direction": m.favourable_direction,
                     "status": st.get("status", "ok") if isinstance(st, dict) else "ok",
                     "statistics": st, "included": r["included"], "excluded": r["excluded"],
                     "not_available": r["not_available"], "own_value": o.get("value"), "own_status": o.get("status"),
                     "own_reason": o.get("reason"), "delta_to_median": r.get("delta_to_median"),
                     "rank": r.get("rank"), "rank_of": r.get("rank_of"), "rank_label": r.get("rank_label")})
    reviewed = sum(1 for d in docs if d["review_status"] == "reviewed")
    return {"basket": {k: b[k] for k in ("id", "name", "sector", "synthetic", "status", "version")},
            "fiscal_year": fy, "min_peers": cfg.min_valid_peers_for_percentile,
            "basis": "reviewed values only" if reviewed_only else "unreviewed preview",
            "synthetic": b["synthetic"], "companies": [d["company"] | {"review_status": d["review_status"],
                                                                        "source": d["source"]} for d in docs],
            "reviewed_companies": reviewed, "kpis": kpis, "years": sorted(years)}


# ----------------------------------------------------------------------------------------------- reviewing


def review_company(tenant_id: str, s: sc.Scope, company_id: str, decision: str, reason: str) -> dict[str, Any]:
    """A reviewer confirms (or rejects) a company's extracted facts — never automatically (spec K2 step 9)."""
    if not s.can("fpa:peer:review"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:peer:review", "reviewing peer facts"), permission="fpa:peer:review")
    if decision not in ("confirmed", "excluded", "needs_correction", "reopened"):
        raise _err(422, "MISSING_INPUT", "decision is confirmed, excluded, needs_correction or reopened.")
    if len((reason or "").strip()) < 10:
        raise _err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    c = store.q("SELECT * FROM fpa_peer_company WHERE tenant_id=%s AND id=%s", (tenant_id, company_id), one=True)
    if not c:
        raise _err(404, "NOT_FOUND", "No such peer company.")
    if c["synthetic"]:
        raise _err(422, "NOT_COMPARABLE", "A synthetic fixture company is never reviewed into a benchmark.")
    new = {"confirmed": "confirmed", "excluded": "excluded", "needs_correction": "needs_correction",
           "reopened": "not_reviewed"}[decision]
    with store.tx() as cur:
        cur.execute("UPDATE fpa_peer_fact SET review_status=%s WHERE tenant_id=%s AND company_id=%s",
                    (new, tenant_id, company_id))
        cur.execute("INSERT INTO fpa_peer_review (tenant_id, subject_kind, subject_id, decision, reason, actor) "
                    "VALUES (%s,'company',%s,%s,%s,%s)", (tenant_id, company_id, decision, reason.strip(), s.user_id))
        store.event(cur, tenant_id, "fpa_peer_reviewed", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-peer:{company_id}", reason=reason.strip()[:300], origin_service="fpa",
                    payload={"company": company_id, "decision": decision})
    return {"company_id": company_id, "review_status": new}


def set_member(tenant_id: str, s: sc.Scope, basket_id: str, company_id: str, included: bool, reason: str) -> dict[str, Any]:
    if not (s.can("fpa:peer:review") or s.can("fpa:peer:extract")):
        raise _err(403, "ACCESS_DENIED", "Editing a peer basket needs a peer role.")
    if len((reason or "").strip()) < 10:
        raise _err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    with store.tx() as cur:
        b = store.row(cur.execute("SELECT * FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s FOR UPDATE",
                                  (tenant_id, basket_id)).fetchone())
        if not b:
            raise _err(404, "NOT_FOUND", "No such peer basket.")
        if b["status"] == "published":
            raise _err(409, "STALE_VERSION", "A published basket is frozen: start a peer review workspace to change it.")
        members = [{**m, "included": included, "note": reason.strip()} if m["company_id"] == company_id else m
                   for m in b["members"]]
        if not any(m["company_id"] == company_id for m in members):
            raise _err(404, "NOT_FOUND", "That company is not in the basket.")
        cur.execute("UPDATE fpa_peer_basket SET members=%s, version=version+1 WHERE tenant_id=%s AND id=%s",
                    (store.j(members), tenant_id, basket_id))
        cur.execute("INSERT INTO fpa_peer_review (tenant_id, subject_kind, subject_id, decision, reason, actor) "
                    "VALUES (%s,'basket_member',%s,%s,%s,%s)",
                    (tenant_id, f"{basket_id}:{company_id}", "confirmed" if included else "excluded", reason.strip(),
                     s.user_id))
    return store.q("SELECT * FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s", (tenant_id, basket_id), one=True)


def publish_snapshot(cur: Any, tenant_id: str, basket_id: str, actor: str, review_id: str | None) -> dict[str, Any]:
    """W07 G4 passed: freeze the reviewed benchmark (reviewed facts only) with its hash."""
    res = benchmark(tenant_id, basket_id, reviewed_only=True)
    facts = store.q("SELECT id, value, vintage, review_status FROM fpa_peer_fact WHERE tenant_id=%s AND company_id = ANY(%s) "
                    "ORDER BY id", (tenant_id, [c["company_id"] for c in res["companies"]]))
    content = {"benchmark": res, "facts": [[f["id"], f["value"], f["vintage"]] for f in facts], "review": review_id}
    sid = store.next_id(cur, tenant_id, "fpa_peer_snapshot", "ps")
    h = store.sha256(content)
    cur.execute("INSERT INTO fpa_peer_snapshot (tenant_id, id, basket_id, fiscal_year, content, content_hash, published_by) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)", (tenant_id, sid, basket_id, res["fiscal_year"] or 0, store.j(content), h, actor))
    cur.execute("UPDATE fpa_peer_basket SET status='published', version=version+1 WHERE tenant_id=%s AND id=%s",
                (tenant_id, basket_id))
    store.event(cur, tenant_id, "fpa_peer_snapshot_published", actor_type="human", actor_id=actor,
                correlation_id=f"fpa-peer:{basket_id}", origin_service="fpa", payload={"snapshot": sid, "hash": h})
    return {"snapshot": sid, "hash": h}


def snapshot_state(tenant_id: str, snap: dict[str, Any]) -> str:
    """``current`` or ``stale`` (a fact it used changed value or vintage since it was published — e.g. an amended
    filing). The snapshot itself never changes."""
    now = {f["id"]: (f["value"], f["vintage"]) for f in store.q(
        "SELECT id, value, vintage FROM fpa_peer_fact WHERE tenant_id=%s AND id = ANY(%s)",
        (tenant_id, [x[0] for x in snap["content"]["facts"]]))}
    for fid, value, vintage in snap["content"]["facts"]:
        if now.get(fid) != (value, vintage):
            return "stale"
    return "current"


def fact_evidence(tenant_id: str, fact_id: str) -> dict[str, Any]:
    f = store.q("SELECT * FROM fpa_peer_fact WHERE tenant_id=%s AND id=%s", (tenant_id, fact_id), one=True)
    if not f:
        raise _err(404, "NOT_FOUND", "No such fact.")
    c = store.q("SELECT * FROM fpa_peer_company WHERE tenant_id=%s AND id=%s", (tenant_id, f["company_id"]), one=True)
    hist = store.q("SELECT decision, reason, actor, at FROM fpa_peer_review WHERE tenant_id=%s AND subject_id=%s "
                   "ORDER BY at", (tenant_id, f["company_id"]))
    if not f["synthetic"]:
        f = {**f, "source_url": None}
    return {"fact": f, "company": _company_row(c) if c else c,
            "reviews": [{**h, "reason": PA.scrub(h["reason"])} for h in hist],
            "export_policy": "Link to the official filing only; the original document is not redistributed."}


def overview(tenant_id: str, viewer: sc.Scope | None = None) -> dict[str, Any]:
    """Baskets with their latest snapshot state (the dashboard's selector and the Overview tile). A business seat
    (``viewer`` without ``fpa:configure``) does not see the synthetic fixture baskets."""
    out = []
    for b in store.q("SELECT * FROM fpa_peer_basket WHERE tenant_id=%s ORDER BY synthetic, id", (tenant_id,)):
        if b["synthetic"] and not sees_fixtures(viewer):
            continue
        snap = store.q("SELECT * FROM fpa_peer_snapshot WHERE tenant_id=%s AND basket_id=%s ORDER BY published_at DESC LIMIT 1",
                       (tenant_id, b["id"]), one=True)
        n_rev = store.q("SELECT count(DISTINCT company_id) AS n FROM fpa_peer_fact WHERE tenant_id=%s AND company_id = ANY(%s) "
                        "AND review_status='confirmed'", (tenant_id, [m["company_id"] for m in b["members"]]), one=True)["n"]
        members = b["members"] if b["synthetic"] else [{**m, "note": PA.scrub(m.get("note"))} for m in b["members"]]
        out.append({**b, "members": members, "included": sum(1 for m in b["members"] if m.get("included")),
                    "reviewed_companies": n_rev,
                    "snapshot": ({"id": snap["id"], "hash": snap["content_hash"], "published_at": snap["published_at"],
                                  "state": snapshot_state(tenant_id, snap)} if snap else None)})
    return {"baskets": out}


# ----------------------------------------------------------------------------------------------- the peer analyst

AGENT_ID = "budgeting_fpa.peer_analyst"


class PeerNote(BaseModel):
    kind: Literal["comparability", "exclusion", "too_few_peers", "data_gap"]
    company_id: str | None = None
    metric_id: str | None = None
    note: str = Field(description="One or two sentences for the reviewer; figures only as the evidence writes them")
    refs: list[str] = Field(default_factory=list, description="Evidence keys (F1, F2...) the note relies on")


class PeerNotesOut(BaseModel):
    summary: str = ""
    notes: list[PeerNote] = Field(default_factory=list)


def _evidence(d: dict[str, Any]) -> tuple[dict[str, str], str]:
    """The basket as numbered evidence lines (F1...) the agent cites: companies, then each KPI's peers and exclusions."""
    lines: dict[str, str] = {}

    def add(text: str) -> None:
        lines[f"F{len(lines) + 1}"] = text

    for c in d["companies"]:
        add(f"company {c['company_id']} ({issuerName(c)}): review status {c.get('review_status')}, "
            f"fiscal year end {c.get('fiscal_year_end') or 'not stated'}, region {c.get('country') or c.get('region') or 'not stated'}")
    for k in d["kpis"]:
        st = k["statistics"] if isinstance(k["statistics"], dict) else {}
        add(f"KPI {k['metric_id']} ({k['name']}, {k['unit']}): status {k['status']}, {len(k['included'])} valid peers "
            f"(minimum {d['min_peers']}), median {st.get('median')}, controls {', '.join(k['comparability_controls']) or 'none'}")
        for x in k["included"]:
            flags = x.get("comparability_flags") or []
            add(f"KPI {k['metric_id']} {x['company_id']}: value {x.get('value')}, period end {x.get('period_end')}, "
                f"filings {', '.join(x.get('filing_ids') or []) or 'none'}" + (f", flags {', '.join(map(str, flags))}" if flags else ""))
        for x in k["excluded"]:
            add(f"KPI {k['metric_id']} {x.get('company_id')}: excluded ({x.get('reason') or 'no reason given'})")
        for x in k["not_available"]:
            add(f"KPI {k['metric_id']} {x.get('company_id') if isinstance(x, dict) else x}: not available")
    return lines, "\n".join(f"{key}: {v}" for key, v in lines.items())


def issuerName(c: dict[str, Any]) -> str:  # noqa: N802 — the screen's word for a company's display name
    return PA.scrub(str(c.get("name") or c.get("company_id")))


def _llm_notes(agent: dict[str, Any], system: str, user: str) -> PeerNotesOut | None:
    from modules._platform.providers import structured  # noqa: PLC0415

    return structured(agent, [{"role": "system", "content": system}, {"role": "user", "content": user}], PeerNotesOut)


CALL = _llm_notes  # replaced in tests


def propose_notes(tenant_id: str, s: sc.Scope, basket_id: str) -> dict[str, Any]:
    """The peer analyst reads the basket's extracted facts and proposes comparability notes and exclusions for the
    reviewer. A proposal only: nothing changes until a person records a review or a membership with their own reason.
    Every figure in a note is checked against the facts; a note with an unchecked figure is kept, marked ungrounded."""
    from auto_ontology.server import ai_budget, grounding  # noqa: PLC0415
    from modules._platform import registry  # noqa: PLC0415

    if not (s.can("fpa:peer:review") or s.can("fpa:peer:extract")):
        raise _err(403, "ACCESS_DENIED", "Asking the peer analyst needs a peer role.")
    d = benchmark(tenant_id, basket_id, viewer=s)
    m = registry.get("budgeting_fpa")
    agent = m.agents()["peer_analyst"]
    system = "\n\n".join([agent.get("role", ""), *(m.prompt(p) for p in agent.get("prompts") or []),
                           *(m.skill(k) for k in agent.get("skills") or []),
                           "Cite the evidence keys (F1, F2...) of each note in refs. Quote a figure only exactly as an "
                           "evidence line writes it. Every note is a proposal for the reviewer: never say a fact is "
                           "confirmed or certified."])
    lines, listing = _evidence(d)
    user = f"Peer basket {d['basket']['name']} ({d['basket']['status']}), fiscal year {d['fiscal_year']}.\nEvidence:\n{listing}"
    out: PeerNotesOut | None = None
    error = None
    try:
        with ai_budget.for_tenant(tenant_id, "work", agent=AGENT_ID, subject=("peer_basket", basket_id)):
            out = CALL(agent, system, user)
        if out is None:
            error = "The peer analyst's answer could not be read."
    except ai_budget.AIGateError as exc:
        raise ai_budget.http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001 — the run fails visibly; nothing changes
        error = str(exc)[:300]
    companies = {c["company_id"] for c in d["companies"]}
    metrics = {k["metric_id"] for k in d["kpis"]}
    notes = []
    for n in (out.notes if out else []):
        refs = [r for r in n.refs if r in lines]
        ev = "\n".join(lines[r] for r in refs) or listing
        bad = grounding.ungrounded(n.note, ev)
        notes.append({**n.model_dump(), "refs": refs, "evidence": [lines[r] for r in refs],
                      "company_id": n.company_id if n.company_id in companies else None,
                      "metric_id": n.metric_id if n.metric_id in metrics else None,
                      "ungrounded": bad, "grounded": not bad and bool(refs)})
    status = "failed" if error else "proposed"
    with store.tx() as cur:
        row = store.row(cur.execute(
            "INSERT INTO fpa_peer_proposal (tenant_id, basket_id, basket_version, agent_id, notes, summary, status, "
            "model_error, requested_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
            (tenant_id, basket_id, d["basket"]["version"], AGENT_ID, store.j(notes), (out.summary if out else "")[:2000],
             status, error, s.user_id)).fetchone())
        store.event(cur, tenant_id, "fpa_peer_notes_proposed", actor_type="agent", actor_id=f"agent:{AGENT_ID}",
                    correlation_id=f"fpa-peer:{basket_id}", origin_service="fpa", on_behalf_of=s.user_id,
                    payload={"proposal": row["id"], "notes": len(notes), "status": status})
    return _proposal(row)


def _proposal(r: dict[str, Any] | None) -> dict[str, Any] | None:
    if not r:
        return None
    from auto_ontology.server import agents_registry  # noqa: PLC0415

    return {**r, "table": "fpa_peer_proposal", "agent_name": agents_registry.name_of(r["agent_id"]),
            "summary": PA.scrub(r["summary"]), "notes": [{**n, "note": PA.scrub(n["note"])} for n in r["notes"]]}


def latest_notes(tenant_id: str, s: sc.Scope, basket_id: str) -> dict[str, Any]:
    benchmark(tenant_id, basket_id, viewer=s)  # the same visibility as the basket
    r = store.q("SELECT * FROM fpa_peer_proposal WHERE tenant_id=%s AND basket_id=%s ORDER BY id DESC LIMIT 1",
                (tenant_id, basket_id), one=True)
    return {"proposal": _proposal(r)}
