"""Digital Diagnostics, evidence first (Step 05 §6; slice P0-E): deterministic findings, then guarded prose.

The findings are computed, not generated: control failures, material variances against the approved budget (the
engine's materiality with the organisation's thresholds), material movements against the same months a year earlier,
the volume/price split where a one-product revenue relation holds, operational driver movements (descriptive — a
driver that moves *coincides* with a variance, it is not called a cause), robust monthly anomalies (median absolute
deviation, method and data-size caveat stated) and the missing outlook months. Each finding carries its
classification (``VERIFIED_CALCULATION`` / ``VERIFIED_SOURCE_FACT`` / ``HYPOTHESIS``), evidence, the evidence still
needed, an owner role and a next action. Ranked: hard failures first, then financial impact. No confidence score.

The brief (what an analyst agent may say) is built from the same figures as claims with numbered evidence and checked
by the platform's output guard (``ai_governance.guards.verify_result``) before it is stored: an unsupported figure,
a sign inversion or an actual after the cutoff is rejected, a hypothesis is never upgraded (BL-060…068). No model
runs here and no SQL is written: background baseline work never calls Text-to-SQL (``text_sql_policy``).
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import Any

from . import calc

ANALYST = "ff.fpa.financial_analyst"
DIAGNOSTICS = "ff.fpa.diagnostics"
CLASSES = (
    "VERIFIED_CALCULATION",
    "VERIFIED_SOURCE_FACT",
    "EVIDENCE_BACKED_EXPLANATION",
    "HYPOTHESIS",
    "USER_STATEMENT",
    "UNKNOWN",
)
LINE_LABEL = {
    "revenue": "Revenue",
    "cogs": "Cost of sales",
    "personnel": "Personnel",
    "other_opex": "Other opex",
    "depreciation": "Depreciation",
    "interest": "Interest",
    "tax": "Tax",
}
CONTROL_TYPE = {
    "DQ-B03": "MISSING_DATA",
    "DQ-B06": "MAPPING_CONFLICT",
    "DQ-B05": "MAPPING_CONFLICT",
    "MET-01": "MAPPING_CONFLICT",
}


def _fid(*parts: str) -> str:
    return "F-" + hashlib.sha256("|".join(parts).encode()).hexdigest()[:10]


def m(v: float | Decimal | None, ccy: str = "") -> str:
    """Money in millions with one decimal — the one format statements and their evidence share."""
    if v is None:
        return "unavailable"
    x = round(float(v) / 1e6, 1)
    return f"{x if x != 0 else 0.0:,.1f} million" + (f" {ccy}" if ccy else "")


def findings(
    results: dict[str, Any],
    checks: list[dict[str, Any]],
    periods: dict[str, Any],
    outlook: dict[str, Any],
    names_e: dict[str, str],
    names_b: dict[str, str],
    materiality: tuple[float, float],
    pl: list[dict[str, Any]],
    prior: list[str],
    ytd: list[str],
    tenant_id: str,
    entities: set[str],
    budget_rows: list[dict[str, Any]] | None = None,
    cases: list[dict[str, Any]] | None = None,
    currency: str = "",
) -> dict[str, Any]:
    pct, abs_ = materiality
    out: list[dict[str, Any]] = []

    # 1. hard and conditional control results
    for c in checks:
        if c["outcome"] == "FAILED":
            hard = c["severity"] == "HARD"
            out.append(
                {
                    "id": _fid("control", c["id"]),
                    "finding_type": CONTROL_TYPE.get(
                        c["id"], "FINANCIAL_CONTROL_FAILURE" if hard else "MISSING_DATA"
                    ),
                    "classification": "VERIFIED_CALCULATION",
                    "severity": "hard" if hard else "conditional",
                    "title": c["title"],
                    "statement": c["detail"],
                    "impact": None,
                    "affected": c["affected"][:8],
                    "metric_refs": [],
                    "evidence": [
                        {"kind": "control", "ref": c["id"], "text": c["detail"]}
                    ],
                    "hypotheses": [],
                    "counterevidence": [],
                    "needed_evidence": [
                        "Corrected source rows or mapping from the data owner"
                    ]
                    if hard
                    else [],
                    "suggested_owner_role": "Financial controller"
                    if c["id"] in ("DQ-B07", "DQ-B15")
                    else "Data steward",
                    "suggested_next_action": "Request correction"
                    if hard
                    else "Investigate",
                    "rank_key": 0 if hard else 1,
                }
            )
    b19 = next((c for c in checks if c["id"] == "DQ-B19"), None)
    if b19 and b19["outcome"] == "NOT_AVAILABLE":
        miss = outlook.get("missing_periods") or []
        out.append(
            {
                "id": _fid("forecast_gap", *miss),
                "finding_type": "FORECAST_GAP",
                "classification": "VERIFIED_SOURCE_FACT",
                "severity": "disclosure",
                "title": "No approved year-end outlook",
                "statement": f"{', '.join(calc.month_label(p) for p in miss)} have no released outlook: the baseline is "
                f"YTD only and no FY{periods.get('fiscal_year')} full-year figure is formed.",
                "impact": None,
                "affected": [calc.month_label(p) for p in miss],
                "metric_refs": [],
                "evidence": [
                    {"kind": "control", "ref": "DQ-B19", "text": b19["detail"]}
                ],
                "hypotheses": [],
                "counterevidence": [],
                "needed_evidence": [
                    "A business-released outlook (W02 gate G4) for the open months"
                ],
                "suggested_owner_role": "Head of FP&A",
                "suggested_next_action": "Decide whether targets may use a qualified YTD-only reference",
                "rank_key": 2,
            }
        )

    # 2. material variances against the approved budget, per business unit and line (the engine's materiality)
    by_case: dict[tuple[str, str], list[str]] = {}
    for cse in cases or []:
        by_case.setdefault((cse.get("bu_id"), cse.get("line")), []).append(cse["id"])
    if budget_rows:
        for b in sorted({r["bu_id"] for r in pl}):
            act = calc.pl_lines(pl, ytd, bus={b})
            bud = calc.pl_lines(budget_rows, ytd, bus={b})
            for ln in calc.EBITDA_LINES:
                a, bb = act.get(ln), bud.get(ln)
                if a is None or bb is None:
                    continue
                var = a - bb
                ok, why = calc.material(var, bb, pct, abs_)
                if not ok:
                    continue
                fav = var > 0
                if ln == "revenue":
                    txt = (
                        f"{names_b.get(b, b)} revenue {calc.range_label(ytd)}: actual {m(a, currency)} against "
                        f"approved budget {m(bb, currency)}, {m(abs(var), currency)} "
                        f"{'above' if fav else 'below'} budget ({'favourable' if fav else 'unfavourable'})."
                    )
                else:  # a cost reads as a positive amount; the variance keeps its profit-effect meaning
                    txt = (
                        f"{names_b.get(b, b)} {LINE_LABEL[ln].lower()} {calc.range_label(ytd)}: cost "
                        f"{m(-a, currency)} against approved budget {m(-bb, currency)}, {m(abs(var), currency)} "
                        f"{'under' if fav else 'over'} budget ({'favourable' if fav else 'unfavourable'})."
                    )
                out.append(
                    {
                        "id": _fid("variance", b, ln, *ytd[-1:]),
                        "finding_type": "MATERIAL_VARIANCE",
                        "classification": "VERIFIED_CALCULATION",
                        "severity": "material",
                        "title": f"{names_b.get(b, b)} · {LINE_LABEL[ln]} vs budget",
                        "statement": txt,
                        "impact": calc.num(var),
                        "favourable": fav,
                        "affected": [names_b.get(b, b)],
                        "metric_refs": [ln],
                        "materiality": why,
                        "evidence": [
                            {
                                "kind": "calculation",
                                "ref": f"bridge:{b}:{ln}",
                                "text": txt,
                            }
                        ],
                        "linked_variance_cases": by_case.get((b, ln), [])[:6],
                        "hypotheses": [],
                        "counterevidence": [],
                        "needed_evidence": [
                            "The business unit owner's explanation (a person's statement, kept apart)"
                        ],
                        "suggested_owner_role": "Budget owner",
                        "suggested_next_action": "Explain the variance",
                        "rank_key": 3,
                    }
                )

    # 3. material movements against the same months a year earlier (headline figures)
    kp = {k["kpi"]: k for k in results["kpis"]}
    for key in ("revenue", "ebitda", "net_profit"):
        k = kp.get(key) or {}
        vp = k.get("vs_prior")
        if not vp or vp.get("delta") is None:
            continue
        ok, why = calc.material(
            Decimal(str(vp["delta"])), Decimal(str(vp["reference"])), pct, abs_
        )
        if not ok:
            continue
        txt = (
            f"{k['label']} {calc.range_label(ytd)} is {m(k['value'], currency)} against {m(vp['reference'], currency)}"
            f" in {calc.range_label(prior)}, a change of {m(vp['delta'], currency)}"
            + (f" ({vp['pct']:+.1f}%)." if vp.get("pct") is not None else ".")
        )
        out.append(
            {
                "id": _fid("prior", key, *ytd[-1:]),
                "finding_type": "MATERIAL_VARIANCE",
                "classification": "VERIFIED_CALCULATION",
                "severity": "material",
                "title": f"{k['label']} vs prior year",
                "statement": txt,
                "impact": vp["delta"],
                "favourable": vp.get("favourable"),
                "affected": [
                    "Group (sum of legal entities)"
                    if len(entities) == len(names_e)
                    else "Scope"
                ],
                "metric_refs": [key],
                "materiality": why,
                "evidence": [
                    {"kind": "calculation", "ref": f"kpi:{key}:vs_prior", "text": txt}
                ],
                "hypotheses": [],
                "counterevidence": [],
                "needed_evidence": [],
                "suggested_owner_role": "FP&A analyst",
                "suggested_next_action": "Investigate the contributors",
                "rank_key": 3,
            }
        )

    # 4. volume / price split (one-product relation per entity, against the prior year)
    for pv in results["price_volume"]["vs_prior_ytd"]:
        if pv["status"] != "AVAILABLE":
            continue
        txt = (
            f"{pv['entity_name']} revenue changed by {m(pv['revenue_change'], currency)}: volume effect "
            f"{m(pv['volume_effect'], currency)}, price effect {m(pv['price_effect'], currency)}, residual "
            f"{m(pv['residual'], currency)} (disclosed)."
        )
        out.append(
            {
                "id": _fid("pv", pv["entity_id"], *ytd[-1:]),
                "finding_type": "DRIVER_CHANGE",
                "classification": "VERIFIED_CALCULATION",
                "severity": "context",
                "title": f"{pv['entity_name']} · volume and price",
                "statement": txt,
                "impact": pv["revenue_change"],
                "affected": [pv["entity_name"]],
                "metric_refs": ["revenue"],
                "evidence": [
                    {"kind": "calculation", "ref": f"pv:{pv['entity_id']}", "text": txt}
                ],
                "hypotheses": [],
                "counterevidence": [],
                "needed_evidence": []
                if abs(pv["residual"] or 0) < 0.01
                else [
                    "Why the ledger revenue differs from volume × price (mix, timing or data)"
                ],
                "suggested_owner_role": "FP&A analyst",
                "suggested_next_action": "Review",
                "rank_key": 4,
            }
        )

    # 5. operational drivers: descriptive, never causal
    for d in results["drivers"]:
        if (
            d.get("status") != "AVAILABLE"
            or d.get("pct") is None
            or abs(d["pct"]) < pct
        ):
            continue
        txt = (
            f"{d['entity_name']} {d['driver']} ({d['unit']}, {d['basis']}) moved {d['pct']:+.1f}% against the same "
            f"months a year earlier."
        )
        out.append(
            {
                "id": _fid("driver", d["entity_id"], d["driver"], *ytd[-1:]),
                "finding_type": "DRIVER_CHANGE",
                "classification": "VERIFIED_SOURCE_FACT",
                "severity": "context",
                "title": f"{d['entity_name']} · {d['driver']}",
                "statement": txt,
                "impact": None,
                "affected": [d["entity_name"]],
                "metric_refs": [],
                "evidence": [
                    {
                        "kind": "source",
                        "ref": f"driver_actual:{d['entity_id']}:{d['driver']}",
                        "text": txt,
                    }
                ],
                "hypotheses": [
                    f"The {d['driver']} movement may have contributed to {d['entity_name']}'s result; it "
                    "coincides with it. No tested attribution closes it to the ledger."
                ],
                "counterevidence": [],
                "needed_evidence": [
                    "A tested attribution that reconciles to the GL bridge"
                ],
                "suggested_owner_role": "FP&A analyst",
                "suggested_next_action": "Investigate",
                "rank_key": 5,
            }
        )

    # 6. robust monthly anomalies per entity and cost line (MAD, stated method)
    months = sorted(set(periods.get("prior_fy") or []) | set(ytd))
    for e in sorted(entities):
        for ln in ("cogs", "personnel", "other_opex"):
            series = []
            for p in months:
                v = calc.pl_lines(pl, [p], {e}).get(ln)
                if v is not None:
                    series.append((p, v))
            for o in calc.robust_outliers(series):
                if o["period"] not in ytd:
                    continue
                txt = (
                    f"{names_e.get(e, e)} {LINE_LABEL[ln].lower()} in {calc.month_label(o['period'])} is "
                    f"{m(o['value'], currency)} against a median of {m(o['median'], currency)} over "
                    f"{len(series)} closed months."
                )
                out.append(
                    {
                        "id": _fid("anomaly", e, ln, o["period"]),
                        "finding_type": "ANOMALY",
                        "classification": "VERIFIED_CALCULATION",
                        "severity": "context",
                        "title": f"{names_e.get(e, e)} · {LINE_LABEL[ln]} in {calc.month_label(o['period'])}",
                        "statement": txt,
                        "impact": None,
                        "affected": [names_e.get(e, e)],
                        "metric_refs": [ln],
                        "method": f"Robust z-score {o['score']} > 3.5 (median absolute deviation over {len(series)} "
                        "months; a short history can flag a seasonal month).",
                        "evidence": [
                            {
                                "kind": "calculation",
                                "ref": f"anomaly:{e}:{ln}:{o['period']}",
                                "text": txt,
                            }
                        ],
                        "hypotheses": [],
                        "counterevidence": [],
                        "needed_evidence": [
                            "The operational or accounting event behind the month"
                        ],
                        "suggested_owner_role": "FP&A analyst",
                        "suggested_next_action": "Investigate",
                        "rank_key": 5,
                    }
                )

    out.sort(key=lambda f: (f["rank_key"], -abs(f.get("impact") or 0)))
    for f in out:
        f.pop("rank_key", None)
    return {
        "findings": out[:40],
        "count": len(out),
        "method": (
            "Deterministic: controls, engine materiality ("
            + f"{pct}% and {abs_:,.0f}"
            + "), ledger-line bridges, "
            "volume/price where a one-product relation holds, MAD anomalies. Drivers are descriptive; hypotheses are "
            "labelled. No confidence score."
        ),
        "brief": _safe_brief(results, out, periods, outlook, tenant_id, currency),
    }


def _safe_brief(
    results: dict[str, Any],
    out: list[dict[str, Any]],
    periods: dict[str, Any],
    outlook: dict[str, Any],
    tenant_id: str,
    currency: str,
) -> dict[str, Any]:
    """The brief never decides the figures: if it fails, the numbers stand and the failure is shown (BL-066)."""
    try:
        return brief(
            results,
            findings_list=out,
            periods=periods,
            outlook=outlook,
            tenant_id=tenant_id,
            currency=currency,
        )
    except Exception as exc:  # noqa: BLE001 — a failed explanation is visible, never a changed figure
        return {
            "agent": ANALYST,
            "status": "FAILED",
            "error": type(exc).__name__,
            "note": "The analyst brief could not be prepared; the calculated figures and controls are unaffected.",
        }


def brief(
    results: dict[str, Any],
    *,
    findings_list: list[dict[str, Any]],
    periods: dict[str, Any],
    outlook: dict[str, Any],
    tenant_id: str,
    currency: str,
) -> dict[str, Any]:
    """The analyst's brief as guarded claims (BaselineFinding) and the diagnostics' contributions and hypotheses
    (DiagnosticsResult), each verified against its evidence by the platform guard before it is stored."""
    from auto_ontology.server.ai_governance import contracts, guards  # noqa: PLC0415

    kp = {k["kpi"]: k for k in results["kpis"]}
    ev: list[dict[str, Any]] = []

    def e(text: str, ref: str, kind: str = "calculation") -> str:
        i = f"E{len(ev) + 1}"
        ev.append(
            {
                "id": i,
                "kind": kind,
                "authority": "engine",
                "tenant_id": tenant_id,
                "currency": currency,
                "text": text,
                "ref": ref,
            }
        )
        return i

    claims = []
    for key in ("revenue", "ebitda"):
        k = kp.get(key) or {}
        if k.get("value") is None:
            continue
        txt = f"{k['label']} {k['window_label']} = {m(k['value'], currency)}"
        refs = [e(txt, f"kpi:{key}")]
        stmt = f"{k['label']} for {calc.range_label(periods['current_ytd'])} is {m(k['value'], currency)}"
        vp = k.get("vs_prior")
        if vp and vp.get("reference") is not None:
            t2 = f"{k['label']} {calc.range_label(periods['prior_ytd'])} = {m(vp['reference'], currency)}"
            refs.append(e(t2, f"kpi:{key}:prior"))
            stmt += f", against {m(vp['reference'], currency)} a year earlier"
        claims.append(
            contracts.Claim(
                id=f"C{len(claims) + 1}",
                statement=stmt + ".",
                evidence=refs,
                value_class="calculation",
                currency=currency,
                period=periods["cutoff"],
            )
        )
    unknowns = (
        [
            f"No released outlook for {', '.join(calc.month_label(p) for p in outlook.get('missing_periods') or [])}"
        ]
        if outlook.get("status") != "RELEASED"
        else []
    )
    bf = contracts.BaselineFinding(
        summary=f"Closed actuals {calc.range_label(periods['current_ytd'])}; YTD only."
        if unknowns
        else f"Closed actuals {calc.range_label(periods['current_ytd'])}.",
        period=periods["cutoff"],
        cutoff=periods["cutoff"],
        metric_refs=["revenue", "ebitda"],
        verified_movements=claims,
        unknowns=unknowns,
        evidence_refs=[x["id"] for x in ev],
    )
    v1 = guards.verify_result(
        ANALYST, bf, ev, {"tenant_id": tenant_id, "cutoff": periods["cutoff"]}
    )

    contrib = []
    br = results.get("bridge") or {}
    for st in br.get("steps") or []:
        if st["kind"] != "delta":
            continue
        txt = (
            f"{LINE_LABEL[st['line']]} actual − budget {calc.range_label(periods['current_ytd'])} = "
            f"{m(st['value'], currency)}"
        )
        contrib.append(
            contracts.Claim(
                id=f"K{len(contrib) + 1}",
                statement=f"{LINE_LABEL[st['line']]} contributes "
                f"{m(st['value'], currency)} to the EBITDA variance against budget.",
                evidence=[e(txt, f"bridge:{st['line']}")],
                value_class="calculation",
                currency=currency,
                label="VERIFIED_CALCULATION",
            )
        )
    hyps = []
    for f in findings_list:
        for h in f.get("hypotheses") or []:
            src = f["evidence"][0]
            hyps.append(
                contracts.Claim(
                    id=f"H{len(hyps) + 1}",
                    statement=h,
                    evidence=[e(src["text"], src["ref"], "source")],
                    value_class="hypothesis",
                    label="HYPOTHESIS",
                )
            )
            if len(hyps) >= 5:
                break
        if len(hyps) >= 5:
            break
    dr = contracts.DiagnosticsResult(
        materiality=f"engine materiality, {results['materiality']['pct']}% and {results['materiality']['abs']:,.0f}",
        computed_contributions=contrib,
        hypotheses=hyps,
        missing_evidence=sorted(
            {x for f in findings_list for x in f.get("needed_evidence") or []}
        )[:8],
        owner_proposals=sorted({f["suggested_owner_role"] for f in findings_list})[:6],
    )
    v2 = guards.verify_result(
        DIAGNOSTICS, dr, ev, {"tenant_id": tenant_id, "cutoff": periods["cutoff"]}
    )
    return {
        "agent": ANALYST,
        "diagnostics_agent": DIAGNOSTICS,
        "model": None,
        "note": "Deterministic pack (no model call): the claims an analyst agent may make, each checked by the "
        "output guard against numbered evidence.",
        "baseline_finding": bf.model_dump(),
        "baseline_finding_check": v1,
        "diagnostics": dr.model_dump(),
        "diagnostics_check": v2,
        "evidence": ev,
    }
