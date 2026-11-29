"""Budgeting & FP&A deterministic gate controls, the gate candidate and what a passed gate does (spec v2.0 G, F3).

Registered into the Work platform when imported (``work/gates.py`` loads this provider on first use):
  * controls — named checks a template lists on a gate (``controls``, ``hard_controls``) or before a decision
    (``gates``). Each reads governed data (the warehouse through the binding, the FP&A store, the engine) and returns
    PASS / FAIL with a reason; none asks a model anything. Hard ones (marked here) can never be overridden.
  * the candidate — the exact version a gate decides on, with its content hash and totals: a budget version, a
    forecast version (engine input hash), a transfer, a closed month's pack, a workforce plan, a peer basket.
  * on passed — G5/G6 of the annual budget freeze and publish it, the forecast release publishes the outlook, the
    budget-control gates approve and apply the transfer, the peer review publishes its snapshot.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from auto_ontology.server.work import gate_review, gates
from auto_ontology.server.work.gates import Check, Ctx, Result

from . import control, data, model, plans, settings, store

logger = logging.getLogger(__name__)
MODULE = "budgeting_fpa"


def _ws(ctx: Ctx) -> dict[str, Any] | None:
    pid = (ctx.process or {}).get("id")
    return store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s", (ctx.tenant_id, pid), one=True) \
        if pid else None


def _art(ctx: Ctx) -> dict[str, Any]:
    ws = _ws(ctx)
    if ws:
        return ws["artifact"] or {}
    return ((ctx.process or {}).get("setup") or {}).get("artifact") or {}


def _setup(ctx: Ctx) -> dict[str, Any]:
    return (ctx.process or {}).get("setup") or {}


def _model_for(ctx: Ctx) -> tuple[Any, Any]:
    """The engine run a financial control checks: the workspace's forecast version, else the working forecast."""
    art = _art(ctx)
    plan_id = art.get("ref") if art.get("kind") in ("forecast_plan", "workforce_plan") else model.working_plan_id(ctx.tenant_id)
    if not plan_id:
        raise data.NeedsSetup("No forecast version to calculate.")
    return model.run(ctx.tenant_id, plan_id)


def _engine_check(control_id: str) -> Any:
    def run(ctx: Ctx, p: dict[str, Any]) -> Result:
        try:
            _, res = _model_for(ctx)
        except data.NeedsSetup as exc:
            return Result(False, "needs_setup", str(exc), unavailable=True)
        c = next((c for c in res.checks if c["control_id"] == control_id), None)
        if c is None:
            return Result(False, "not_run", f"The engine did not run {control_id}.")
        where = ", ".join(str(w) for w in (c.get("where") or [])[:3])
        return Result(c["status"] == "PASS", control_id.lower(),
                      f"{c['status']}: largest difference {c.get('max_abs_diff', 0):.2f} (tolerance 0.01)"
                      + (f" at {where}" if where and c["status"] != "PASS" else "")
                      + f"; engine {res.engine_version}, input {res.input_hash[:12]}")
    return run


def _cutoff_closed(ctx: Ctx, p: dict[str, Any]) -> Result:
    ac = (_ws(ctx) or {}).get("actuals_cutoff") or _setup(ctx).get("actuals_cutoff")
    closed = {r["period"] for r in data.periods(ctx.tenant_id) if r.get("status") == "closed"}
    if ac in closed:
        return Result(True, "cutoff_closed", f"The actuals cutoff {ac} is a closed month.")
    return Result(False, "cutoff_open", f"The actuals cutoff {ac} is not a closed month (closed: up to "
                                         f"{max(closed) if closed else 'none'}).")


def _actuals_complete(ctx: Ctx, p: dict[str, Any]) -> Result:
    ac = (_ws(ctx) or {}).get("actuals_cutoff") or data.cutoff(ctx.tenant_id)
    ents = list(data.hierarchy(ctx.tenant_id)["entities"])
    have_pl = {r["entity_id"] for r in data.read(ctx.tenant_id, "pl_actual") if r["period"] == ac}
    bal: dict[str, list[float]] = {}
    for r in data.read(ctx.tenant_id, "bs_balance"):
        if r["period"] == ac:
            b = bal.setdefault(r["entity_id"], [0.0, 0.0])
            b[0 if r["line"] in data.ASSETS else 1] += float(r["balance"])
    missing = [e for e in ents if e not in have_pl]
    unbalanced = [e for e, (a, le) in bal.items() if abs(a - le) > 0.01]
    no_bs = [e for e in ents if e not in bal]
    if missing or unbalanced or no_bs:
        return Result(False, "actuals_incomplete",
                      f"At {ac}: no P&L actuals for {', '.join(missing) or '—'}; no balance sheet for "
                      f"{', '.join(no_bs) or '—'}; not balancing: {', '.join(unbalanced) or '—'}.")
    return Result(True, "actuals_complete", f"Every entity has P&L actuals and a balancing balance sheet at {ac}.")


def _plan_id(ctx: Ctx) -> str | None:
    art = _art(ctx)
    return art.get("ref") if art.get("kind") == "budget_plan" else None


def _scope_complete(ctx: Ctx, p: dict[str, Any]) -> Result:
    """Every business unit in the workspace's entities that budgets the target's line (in this draft or in the last
    approved budget) has a top-down target; a cost-only unit needs no revenue target."""
    pid = _plan_id(ctx)
    ents = (_ws(ctx) or {}).get("entity_scope") or []
    if not pid or not ents:
        return Result(False, "scope_missing", "The workspace names no budget version or no entity.")
    h = data.hierarchy(ctx.tenant_id)
    targets = store.q("SELECT bu_id, line FROM fpa_target WHERE tenant_id=%s AND plan_id=%s", (ctx.tenant_id, pid))
    tline = max({t["line"] for t in targets} or {"revenue"}, key=lambda ln: sum(1 for t in targets if t["line"] == ln))
    plan = plans.get_plan(ctx.tenant_id, pid)
    ref = plans.budget_for_year(ctx.tenant_id, (plan["fiscal_year"] or 0) - 1, ("approved", "published"))
    lines_of = {r["bu_id"] for r in plans.lines(ctx.tenant_id, pid)} | (
        {r["bu_id"] for r in plans.lines(ctx.tenant_id, ref["id"])
         if tline == "ebitda" or r["line"] == tline} if ref else set())
    bus = [b for b, v in h["bus"].items() if v.get("entity_id") in ents and (b in lines_of or tline == "ebitda")]
    have = {t["bu_id"] for t in targets}
    missing = [h["bus"][b].get("bu_name", b) for b in bus if b not in have]
    if missing:
        return Result(False, "targets_missing", f"No top-down {tline} target for: {', '.join(missing)}.")
    return Result(True, "scope_complete", f"{len(bus)} business units budget {tline} in scope; each has a target.")


def _submissions_complete(ctx: Ctx, p: dict[str, Any]) -> Result:
    pid = _plan_id(ctx)
    if not pid:
        return Result(False, "no_plan", "The workspace names no budget version.")
    subs = store.q("SELECT bu_id, state FROM fpa_submission WHERE tenant_id=%s AND plan_id=%s", (ctx.tenant_id, pid))
    open_ = [s["bu_id"] for s in subs if s["state"] not in ("submitted", "accepted")]
    if not open_:
        return Result(True, "submissions_complete", f"All {len(subs)} submissions are in.")
    accepted = store.q("""SELECT outputs FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key='collect'
                          AND status='completed' ORDER BY iteration DESC LIMIT 1""", (ctx.tenant_id, ctx.process["id"]),
                       one=True)
    note = (((accepted or {}).get("outputs") or {}).get("form") or {}).get("accepted_exceptions")
    if note and len(str(note).strip()) >= 10:
        return Result(True, "exceptions_accepted", f"{len(open_)} open ({', '.join(open_)}), accepted as exceptions: "
                                                   f"{str(note).strip()[:200]}")
    return Result(False, "submissions_open", f"{len(open_)} of {len(subs)} submissions are not in: {', '.join(open_)}.")


def _totals_match(ctx: Ctx, p: dict[str, Any]) -> Result:
    pid = _plan_id(ctx)
    if not pid:
        return Result(False, "no_plan", "The workspace names no budget version.")
    now = plans.totals(plans.lines(ctx.tenant_id, pid))
    h = plans.plan_hash(ctx.tenant_id, pid)
    cand = ctx.candidate or {}
    if cand.get("hash") and cand["hash"] != h:
        return Result(False, "version_changed", f"The budget changed since the decision ({cand['hash'][:12]} → {h[:12]}).")
    if cand.get("totals") and any(abs(float(cand["totals"].get(k, 0)) - v) > 0.01 for k, v in now.items()):
        return Result(False, "totals_differ", "The decided totals differ from the lines.")
    return Result(True, "totals_match", f"Lines add up to the stated totals; version {h[:12]}.")


def _targets_reconciled(ctx: Ctx, p: dict[str, Any]) -> Result:
    pid = _plan_id(ctx)
    if not pid:
        return Result(False, "no_plan", "The workspace names no budget version.")
    from modules.budgeting_fpa.engine import budget as B  # noqa: PLC0415

    t = store.q("SELECT bu_id, line, amount FROM fpa_target WHERE tenant_id=%s AND plan_id=%s", (ctx.tenant_id, pid))
    ls = plans.lines(ctx.tenant_id, pid)
    rec = B.reconcile_targets([{**x, "amount": float(x["amount"])} for x in t],
                              [{"bu_id": r["bu_id"], "line": r["line"], "period": r["period"], "amount": float(r["amount"])}
                               for r in ls])
    no_sub = [r["bu_id"] for r in rec["rows"] if r["status"] == "no_submission"]
    if no_sub:
        names = {b: v.get("bu_name") or b for b, v in data.hierarchy(ctx.tenant_id)["bus"].items()}
        return Result(False, "targets_without_submission",
                      f"Targets without a bottom-up budget: {', '.join(names.get(b, b) for b in no_sub)}.")
    gaps = [r for r in rec["rows"] if r["status"] in ("below", "above")]
    return Result(True, "targets_reconciled", f"Every target has a bottom-up budget; {len(gaps)} gaps shown, none plugged.")


def _cash_floor(ctx: Ctx, p: dict[str, Any]) -> Result:
    try:
        inp, res = _model_for(ctx)
    except data.NeedsSetup as exc:
        return Result(False, "needs_setup", str(exc), unavailable=True)
    floor = inp.policies.cash_floor
    cash = res.group.get("closing_cash") or {}
    low = min(((v, k) for k, v in cash.items() if v is not None), default=(None, None))
    short = [k for k, v in (res.group.get("unfunded_shortfall") or {}).items() if v and v > 0.005]
    if short:
        return Result(False, "cash_floor_breach", f"Unfunded shortfall below the minimum cash in {', '.join(short[:4])}.")
    if low[0] is not None and low[0] < floor - 0.005:
        return Result(False, "cash_floor_breach", f"Closing cash {low[0]:,.0f} in {low[1]} is below the minimum {floor:,.0f}.")
    return Result(True, "cash_floor_ok", f"Lowest closing cash {low[0]:,.0f} ({low[1]}) ≥ minimum {floor:,.0f}.")


def _forecast_official(ctx: Ctx, p: dict[str, Any]) -> Result:
    """TS-P1-06: the official predictive run THIS forecast version is built on (or a named declaration that it uses
    none) — never "some official run exists"."""
    from . import predictive_link  # noqa: PLC0415

    ok, code, detail = predictive_link.check(ctx.tenant_id, _art(ctx).get("ref"))
    return Result(ok, code, detail)


def _publish_hash(ctx: Ctx, p: dict[str, Any]) -> Result:
    art = _art(ctx)
    if art.get("kind") == "budget_plan":
        plan = plans.get_plan(ctx.tenant_id, art["ref"])
        h = plans.plan_hash(ctx.tenant_id, art["ref"])
        if plan["status"] not in ("approved", "published") or not plan.get("frozen_hash"):
            return Result(False, "not_approved", f"The budget is {plan['status']}: only an approved budget is published.")
        if plan["frozen_hash"] != h:
            return Result(False, "hash_mismatch", f"Published content {h[:12]} differs from the approved {plan['frozen_hash'][:12]}.")
        return Result(True, "hash_matches", f"The version to publish equals the approved one ({h[:12]}).")
    if art.get("kind") == "monthly_pack":
        snap = store.q("SELECT content_hash FROM fpa_artifact_snapshot WHERE tenant_id=%s AND kind='pack_approved' AND ref=%s "
                       "ORDER BY created_at DESC LIMIT 1", (ctx.tenant_id, f"{ctx.process['id']}:{art.get('ref')}"), one=True)
        now = _pack_content(ctx.tenant_id, art.get("ref"))
        if not snap:
            return Result(False, "not_approved", "The pack has not been signed off.")
        if snap["content_hash"] != store.sha256(now):
            return Result(False, "hash_mismatch", "The pack's figures changed after sign-off.")
        return Result(True, "hash_matches", "The pack to publish equals the signed-off one.")
    return Result(True, "not_applicable", "Nothing is published by this workspace.")


def _transfer(ctx: Ctx) -> dict[str, Any] | None:
    art = _art(ctx)
    return store.q("SELECT * FROM fpa_transfer WHERE tenant_id=%s AND id=%s", (ctx.tenant_id, art.get("ref")), one=True) \
        if art.get("kind") == "transfer" else None


def _transfer_codes(ctx: Ctx, p: dict[str, Any]) -> Result:
    t = _transfer(ctx)
    if not t:
        return Result(False, "no_transfer", "The workspace names no transfer request.")
    codes = {c["budget_code"] for c in data.read(ctx.tenant_id, "budget_code")}
    bad = [c for c in (t["source_code"], t["dest_code"]) if c not in codes]
    if bad:
        return Result(False, "unknown_code", f"Unknown budget code(s): {', '.join(bad)}.")
    return Result(True, "codes_known", f"{t['source_code']} → {t['dest_code']}, {float(t['amount']):,.2f}.")


def _transfer_available(ctx: Ctx, p: dict[str, Any]) -> Result:
    t = _transfer(ctx)
    if not t:
        return Result(False, "no_transfer", "The workspace names no transfer request.")
    from . import scope as sc  # noqa: PLC0415

    s = sc.Scope(ctx.tenant_id, "system:controls", set(), set(), all=True)
    pos = {r["budget_code"]: r for r in control.position(ctx.tenant_id, s)["rows"]}
    src = pos.get(t["source_code"])
    if not src:
        return Result(False, "no_position", f"No budget position for {t['source_code']}.")
    avail = float(src["available"])
    if t["state"] in ("approved", "applied"):
        avail += float(t["amount"])  # the approved transfer is already in the position
    if float(t["amount"]) > avail + 0.005:
        return Result(False, "insufficient_available", f"Transfer {float(t['amount']):,.2f} exceeds the source's "
                                                       f"available budget {avail:,.2f}.")
    return Result(True, "within_available", f"Transfer {float(t['amount']):,.2f} ≤ available {avail:,.2f} on {t['source_code']}.")


def _transfer_once(ctx: Ctx, p: dict[str, Any]) -> Result:
    t = _transfer(ctx)
    if not t:
        return Result(False, "no_transfer", "The workspace names no transfer request.")
    n = store.q("SELECT count(*) AS n FROM work_event WHERE tenant_id=%s AND event_type='fpa_transfer_applied' "
                "AND correlation_id=%s", (ctx.tenant_id, f"fpa-transfer:{t['id']}"), one=True)["n"]
    if n > 1:
        return Result(False, "applied_twice", f"The transfer was applied {n} times.")
    return Result(True, "applied_once", f"Transfer {t['id']} is {t['state']}; applied {n} time(s).")


def _variance_cases(tenant_id: str, period: str | None) -> list[dict[str, Any]]:
    return store.q("SELECT * FROM fpa_variance_case WHERE tenant_id=%s AND period=%s AND material", (tenant_id, period))


def _variances_explained(ctx: Ctx, p: dict[str, Any]) -> Result:
    period = _art(ctx).get("ref") or (_ws(ctx) or {}).get("actuals_cutoff")
    cases = _variance_cases(ctx.tenant_id, period)
    open_ = [c["id"] for c in cases if not (c.get("explanation") or "").strip()]
    if open_:
        return Result(False, "unexplained", f"{len(open_)} of {len(cases)} material variances have no explanation.")
    return Result(True, "explained", f"All {len(cases)} material variances of {period} are explained.")


def _pack_content(tenant_id: str, period: str | None) -> dict[str, Any]:
    tot: dict[str, Decimal] = {}
    for r in data.read(tenant_id, "pl_actual"):
        if r["period"] == period:
            tot[r["line"]] = tot.get(r["line"], Decimal(0)) + Decimal(str(r["amount"]))
    cases = sorted((c["id"], (c.get("explanation") or "").strip()) for c in _variance_cases(tenant_id, period))
    return {"period": period, "totals": {k: f"{v:.2f}" for k, v in sorted(tot.items())}, "variances": cases}


def _pack_matches(ctx: Ctx, p: dict[str, Any]) -> Result:
    period = _art(ctx).get("ref")
    cand = ctx.candidate or {}
    now = store.sha256(_pack_content(ctx.tenant_id, period))
    if cand.get("hash") and cand["hash"] != now:
        return Result(False, "pack_changed", f"The month's figures changed since the decision ({cand['hash'][:12]} → {now[:12]}).")
    return Result(True, "pack_matches", f"The pack equals the closed month {period} ({now[:12]}).")


def _benefit_evidence(ctx: Ctx, p: dict[str, Any]) -> Result:
    """Benefit evidence: written in the business case form, or a document linked to the process as evidence."""
    pid = (ctx.process or {}).get("id")
    case = store.q("""SELECT outputs FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key='case'
                      AND status='completed' ORDER BY iteration DESC LIMIT 1""", (ctx.tenant_id, pid), one=True)
    ev = (((case or {}).get("outputs") or {}).get("form") or {}).get("benefit_evidence")
    docs = store.q("SELECT count(*) AS n FROM context_link WHERE tenant_id=%s AND subject_type='process' AND subject_id=%s "
                   "AND object_type='document' AND relation_type IN ('benefit_evidence','evidence') AND valid_to IS NULL",
                   (ctx.tenant_id, pid), one=True)
    if (ev and len(str(ev).strip()) >= 10) or (docs or {}).get("n"):
        return Result(True, "benefit_evidence", "Benefit evidence is recorded with the business case.")
    return Result(False, "benefit_evidence_missing", "The business case has no evidence for its benefits.")


def _hr_privacy(ctx: Ctx, p: dict[str, Any]) -> Result:
    text = store.j(ctx.candidate or {})
    if any(k in text for k in ('"annual_cost"', '"salary"', '"date_of_birth"')):
        return Result(False, "hr_detail_exposed", "The version decided on contains individual HR detail.")
    return Result(True, "aggregates_only", "Only workforce aggregates are in the version decided on.")


def _positions_consistent(ctx: Ctx, p: dict[str, Any]) -> Result:
    cut = data.cutoff(ctx.tenant_id)
    ents = set((_ws(ctx) or {}).get("entity_scope") or []) or set(data.hierarchy(ctx.tenant_id)["entities"])
    hc: dict[str, float] = {}
    for r in data.read(ctx.tenant_id, "headcount_monthly"):
        if r["period"] == cut and r["entity_id"] in ents:
            hc[r["entity_id"]] = hc.get(r["entity_id"], 0.0) + float(r["closing_fte"])
    pos: dict[str, float] = {}
    for r in data.positions_aggregate(ctx.tenant_id):
        if r["status"] == "filled" and r["entity_id"] in ents:
            pos[r["entity_id"]] = pos.get(r["entity_id"], 0.0) + r["fte"]
    off = [f"{e}: positions {pos.get(e, 0):.1f} vs headcount {hc[e]:.1f}" for e in hc if abs(pos.get(e, 0) - hc[e]) > 0.5]
    if off:
        return Result(False, "positions_inconsistent", "Filled positions differ from the headcount: " + "; ".join(off[:4]))
    return Result(True, "positions_consistent", f"Filled positions match the headcount at {cut}.")


def _basket(ctx: Ctx) -> dict[str, Any] | None:
    art = _art(ctx)
    return store.q("SELECT * FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s", (ctx.tenant_id, art.get("ref")), one=True) \
        if art.get("ref") else None


def _peer_defined(ctx: Ctx, p: dict[str, Any]) -> Result:
    b = _basket(ctx)
    inc = [m for m in (b or {}).get("members") or [] if m.get("included")]
    if not inc:
        return Result(False, "basket_empty", "No peer basket with included companies.")
    return Result(True, "basket_defined", f"{len(inc)} companies included in {b['name']}.")


def _peer_facts(ctx: Ctx) -> list[dict[str, Any]]:
    b = _basket(ctx) or {}
    ids = [m["company_id"] for m in b.get("members") or [] if m.get("included")]
    return store.q("SELECT * FROM fpa_peer_fact WHERE tenant_id=%s AND company_id = ANY(%s)", (ctx.tenant_id, ids)) if ids else []


def _peer_licensed(ctx: Ctx, p: dict[str, Any]) -> Result:
    facts = _peer_facts(ctx)
    synth = [f for f in facts if f["synthetic"]]
    if synth:
        return Result(False, "synthetic_in_official", f"{len(synth)} synthetic fixture facts cannot be in an official benchmark.")
    allowed = settings.model(ctx.tenant_id).peer_benchmarking.sources
    bad = [f for f in facts if "sec_edgar" not in allowed or not str(f.get("source_url") or "").startswith("https://data.sec.gov/")]
    if bad:
        return Result(False, "source_not_allowed", f"{len(bad)} facts come from a source not allowed for this organisation.")
    return Result(True, "sources_allowed", f"{len(facts)} facts from SEC EDGAR (public data; links only, no redistribution).")


def _peer_reviewed(ctx: Ctx, p: dict[str, Any]) -> Result:
    facts = _peer_facts(ctx)
    unrev = [f for f in facts if f["review_status"] != "confirmed"]
    if not facts:
        return Result(False, "no_facts", "No facts for the basket.")
    if unrev:
        return Result(False, "unreviewed_facts", f"{len(unrev)} of {len(facts)} facts are not reviewed by a person.")
    return Result(True, "reviewed_only", f"All {len(facts)} facts were reviewed by a person.")


def _peer_min(ctx: Ctx, p: dict[str, Any]) -> Result:
    from . import peers  # noqa: PLC0415

    b = _basket(ctx)
    if not b:
        return Result(False, "no_basket", "No peer basket.")
    res = peers.benchmark(ctx.tenant_id, b["id"], reviewed_only=True)
    small = [k["metric_id"] for k in res["kpis"] if k["status"] == "insufficient_peers"]
    if small:
        return Result(False, "small_sample", f"Too few valid peers for percentiles on: {', '.join(small)} "
                                             f"(minimum {res['min_peers']}).")
    return Result(True, "enough_peers", f"Every KPI has at least {res['min_peers']} valid peers.")


CHECKS = [
    Check("fpa_cutoff_closed", "The actuals cutoff is a closed month", {}, _cutoff_closed, hard=True, module=MODULE),
    Check("fpa_actuals_complete", "Actuals are complete at the cutoff", {}, _actuals_complete, module=MODULE),
    Check("fpa_scope_complete", "Every business unit in scope has a target", {}, _scope_complete, module=MODULE),
    Check("fpa_submissions_complete", "Submissions are in or accepted as exceptions", {}, _submissions_complete,
          module=MODULE),
    Check("fpa_budget_totals_match", "The budget's totals equal its lines (exact version)", {}, _totals_match, hard=True,
          module=MODULE),
    Check("fpa_targets_reconciled", "Targets and bottom-up budgets are reconciled, gap not plugged", {},
          _targets_reconciled, module=MODULE),
    Check("fpa_bs_balances", "Balance sheet balances every month", {}, _engine_check("bs_balances"), hard=True,
          module=MODULE),
    Check("fpa_cash_ties", "Closing cash ties to the cash flow every month", {}, _engine_check("cash_ties"), hard=True,
          module=MODULE),
    Check("fpa_no_closed_period_change", "Closed months are unchanged", {}, _engine_check("no_closed_period_change"),
          hard=True, module=MODULE),
    Check("fpa_fte_rollforward", "FTE roll-forward holds every month", {}, _engine_check("fte_rollforward"), hard=True,
          module=MODULE),
    Check("fpa_cash_floor", "Closing cash stays above the minimum cash", {}, _cash_floor, module=MODULE),
    Check("fpa_forecast_run_official", "The forecast names the official predictive run it uses", {}, _forecast_official,
          module=MODULE),
    Check("fpa_publish_hash_matches", "What is published equals what was approved", {}, _publish_hash, hard=True,
          module=MODULE),
    Check("fpa_transfer_codes_known", "The transfer names known budget codes", {}, _transfer_codes, module=MODULE),
    Check("fpa_transfer_within_available", "The transfer is within the source's available budget", {},
          _transfer_available, hard=True, module=MODULE),
    Check("fpa_transfer_applied_once", "The transfer is applied at most once", {}, _transfer_once, hard=True,
          module=MODULE),
    Check("fpa_variances_explained", "Material variances are explained", {}, _variances_explained, module=MODULE),
    Check("fpa_pack_matches_close", "The pack equals the closed month's figures", {}, _pack_matches, hard=True,
          module=MODULE),
    Check("fpa_benefit_evidence_present", "The business case has benefit evidence", {}, _benefit_evidence, module=MODULE),
    Check("fpa_hr_privacy", "No individual HR detail in the version decided on", {}, _hr_privacy, hard=True,
          module=MODULE),
    Check("fpa_positions_consistent", "Positions match the headcount", {}, _positions_consistent, module=MODULE),
    Check("fpa_peer_basket_defined", "The peer basket has included companies", {}, _peer_defined, module=MODULE),
    Check("fpa_peer_sources_licensed", "Every peer fact comes from an allowed, real source", {}, _peer_licensed,
          hard=True, module=MODULE),
    Check("fpa_peer_reviewed_only", "Only reviewed facts in the official benchmark", {}, _peer_reviewed, hard=True,
          module=MODULE),
    Check("fpa_peer_min_count", "Enough valid peers for percentiles", {}, _peer_min, module=MODULE),
]
for _c in CHECKS:
    gates.register(_c)


# ----------------------------------------------------------------------------------------------- the candidate


def candidate(tenant_id: str, proc: dict[str, Any]) -> dict[str, Any]:
    """The exact version a gate decides on (kind, ref, content hash, totals, facts for the review agent)."""
    ws = store.q("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s", (tenant_id, proc["id"]), one=True)
    art = (ws or {}).get("artifact") or ((proc.get("setup") or {}).get("artifact") or {})
    kind, ref = art.get("kind"), art.get("ref")
    facts: list[dict[str, Any]] = [{"id": "workspace", "label": "Workspace", "value": f"{(ws or {}).get('title')} "
                                    f"({(ws or {}).get('template_key')}, cutoff {(ws or {}).get('actuals_cutoff')})"}]
    if kind == "target_package":  # the Step 06 target G1: the exact submitted target revision (targets/service.py)
        from auto_ontology.server.targets import service as targets  # noqa: PLC0415

        return targets.candidate(tenant_id, proc)
    if kind == "budget_cycle":  # Step 07 G2/G3: the frozen completion manifest, then the calculation run (budget/)
        from auto_ontology.server.budget import service as budget  # noqa: PLC0415

        return budget.candidate(tenant_id, proc)
    try:
        if kind == "budget_plan" and ref:
            p = plans.get_plan(tenant_id, ref)
            t = plans.totals(plans.lines(tenant_id, ref))
            subs = store.q("SELECT state, count(*) AS n FROM fpa_submission WHERE tenant_id=%s AND plan_id=%s GROUP BY state",
                           (tenant_id, ref))
            facts += [{"id": f"total.{k}", "label": f"Budget total {k}", "value": round(v, 2)} for k, v in t.items()]
            facts += [{"id": "status", "label": "Version status", "value": p["status"]},
                      {"id": "submissions", "label": "Submissions by state",
                       "value": ", ".join(f"{s['state']} {s['n']}" for s in subs)}]
            return {"kind": kind, "ref": ref, "hash": plans.plan_hash(tenant_id, ref), "totals": t, "facts": facts}
        if kind in ("forecast_plan", "workforce_plan") and ref:
            inp, res = model.run(tenant_id, ref)
            k = model.kpis(res)
            facts += [{"id": f"kpi.{n}", "label": n.replace("_", " "), "value": v} for n, v in k.items()]
            facts += [{"id": f"check.{c['control_id']}", "label": f"Engine check {c['control_id']}", "value": c["status"]}
                      for c in res.checks]
            if kind == "workforce_plan":  # aggregates only (HR detail never leaves HR)
                facts = [f for f in facts if "salary" not in f["label"]]
            return {"kind": kind, "ref": ref, "hash": res.input_hash, "totals": k, "facts": facts}
        if kind == "transfer" and ref:
            t = store.q("SELECT * FROM fpa_transfer WHERE tenant_id=%s AND id=%s", (tenant_id, ref), one=True)
            body = {k2: str(t[k2]) for k2 in ("source_code", "dest_code", "amount", "reason")}
            facts += [{"id": f"transfer.{k2}", "label": k2.replace("_", " "), "value": v} for k2, v in body.items()]
            return {"kind": kind, "ref": ref, "hash": store.sha256(body), "totals": {"amount": float(t["amount"])},
                    "facts": facts}
        if kind == "monthly_pack":
            c = _pack_content(tenant_id, ref)
            facts += [{"id": f"actual.{k2}", "label": f"Actual {k2} {ref}", "value": v} for k2, v in c["totals"].items()]
            facts.append({"id": "variances", "label": "Material variances (explained)",
                          "value": f"{sum(1 for _, e in c['variances'] if e)} of {len(c['variances'])}"})
            return {"kind": kind, "ref": ref, "hash": store.sha256(c), "totals": c["totals"], "facts": facts}
        if kind == "peer_basket" and ref:
            b = store.q("SELECT * FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s", (tenant_id, ref), one=True)
            ids = sorted(m["company_id"] for m in (b or {}).get("members") or [] if m.get("included"))
            fs = store.q("SELECT id, value, review_status, vintage FROM fpa_peer_fact WHERE tenant_id=%s AND company_id = ANY(%s) "
                         "ORDER BY id", (tenant_id, ids)) if ids else []
            body = {"members": ids, "facts": [[f["id"], f["value"], f["review_status"], f["vintage"]] for f in fs]}
            facts += [{"id": "peers", "label": "Included peers", "value": len(ids)},
                      {"id": "reviewed", "label": "Facts reviewed", "value": sum(1 for f in fs if f["review_status"] == "confirmed")},
                      {"id": "facts", "label": "Facts in the basket", "value": len(fs)}]
            return {"kind": kind, "ref": ref, "hash": store.sha256(body), "totals": {"peers": len(ids)}, "facts": facts}
    except data.NeedsSetup as exc:
        facts.append({"id": "needs_setup", "label": "Data", "value": str(exc)})
    return {"kind": kind or "process_inputs", "ref": ref or proc["id"], "hash": "", "totals": {}, "facts": facts}


gate_review.register_candidate(MODULE, candidate)


# ----------------------------------------------------------------------------------------------- when a gate passes


def on_passed(cur: Any, tenant_id: str, proc: dict[str, Any], gate_id: str, review_id: str | None, decider: str) -> None:
    ws = store.row(cur.execute("SELECT * FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s",
                               (tenant_id, proc["id"])).fetchone())
    if not ws:
        return
    key, art = ws["template_key"], ws["artifact"] or {}
    if art.get("kind") == "target_package":  # Step 06: G1 approves exactly the decided target revision, nothing else
        if gate_id == "G1":
            from auto_ontology.server.targets import service as targets  # noqa: PLC0415

            targets.on_g1_passed(cur, tenant_id, proc, review_id, decider)
        return
    if art.get("kind") == "budget_cycle":  # Step 07: G2 accepts the manifest, G3 records the reconciled draft — never
        from auto_ontology.server.budget import service as budget  # noqa: PLC0415 — an approved or published budget

        budget.on_gate_passed(cur, tenant_id, proc, gate_id, review_id, decider)
        return
    if key == "W01" and gate_id == "G5":
        plans.freeze(cur, tenant_id, art["ref"], decider, "approved", review_id)
    elif key == "W01" and gate_id == "G6":
        plans.freeze(cur, tenant_id, art["ref"], decider, "published", review_id)
    elif (key == "W02" and gate_id == "G4") or (key == "WS5" and gate_id == "G1"):  # the outlook is released
        cur.execute("UPDATE fpa_plan SET status='superseded', version=version+1 WHERE tenant_id=%s AND kind='forecast' "
                    "AND status='published' AND id<>%s", (tenant_id, art["ref"]))
        cur.execute("UPDATE fpa_plan SET status='published', published_by=%s, published_at=now(), version=version+1 "
                    "WHERE tenant_id=%s AND id=%s", (decider, tenant_id, art["ref"]))
        # TS-P0-04: the released outlook keeps the exact input it was released with
        try:
            model.pin(cur, tenant_id, art["ref"], model._assemble(tenant_id, art["ref"]),
                      f"released at {key} {gate_id} (review {review_id})", decider)
        except data.NeedsSetup:  # the gate's own checks passed on this input; if it cannot be read now, the first
            pass                 # read of the released version pins it (said in the snapshot's "how")
        store.event(cur, tenant_id, "fpa_outlook_released", actor_type="human", actor_id=decider,
                    correlation_id=f"fpa-plan:{art['ref']}", origin_service="fpa",
                    payload={"plan": art["ref"], "review": review_id})
        # B-02: the Brain event commits with the release (a version that could not be pinned here is enqueued by the
        # outbox sweep once its first read pins it)
        from auto_ontology.server.brain import outbox  # noqa: PLC0415

        outbox.enqueue_source(cur, tenant_id, "released_outlook", art["ref"])
    elif key == "W03" and gate_id == "G3":
        control.set_transfer_state(cur, tenant_id, art["ref"], "approved", decider)
    elif key == "W03" and gate_id == "G4":
        control.set_transfer_state(cur, tenant_id, art["ref"], "applied", decider)
    elif key == "W04" and gate_id == "G4":
        c = _pack_content(tenant_id, art.get("ref"))
        sid = store.next_id(cur, tenant_id, "fpa_artifact_snapshot", "snap")
        cur.execute("INSERT INTO fpa_artifact_snapshot (tenant_id, id, kind, ref, content_hash, totals, content, created_by) "
                    "VALUES (%s,%s,'pack_approved',%s,%s,%s,%s,%s)",
                    (tenant_id, sid, f"{proc['id']}:{art.get('ref')}", store.sha256(c), store.j(c["totals"]), store.j(c),
                     decider))
    elif key == "W07" and gate_id == "G4":
        from . import peers  # noqa: PLC0415

        peers.publish_snapshot(cur, tenant_id, art["ref"], decider, review_id)


gate_review.register_on_passed(MODULE, on_passed)
