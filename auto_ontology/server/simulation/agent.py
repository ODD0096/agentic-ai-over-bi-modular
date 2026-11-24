"""The Scenario Challenger's governed inputs (spec 01 §10, slice SIM-H).

Two things, neither of which lets a model produce a number:

- ``draft_prompt``: the spec's Scenario Challenger system prompt (with the assumption-assistant and result-narrator
  instructions as two skills of the same agent, §10 "do not instantiate three redundant agents") is created as an
  immutable **draft** revision of ``budgeting_fpa/ff_scenario_challenger`` through the prompt library
  (``ai_governance.revisions.create_draft``). It is not activated here: activation keeps its own evaluation and
  four-eyes rules. Only an organisation administrator drafts.
- ``challenge``: a deterministic challenge pack. The comparison of the chosen revisions on one pinned baseline is turned
  into evidence items (one per engine figure, with its exact text) and into claims that cite them; the platform's own
  output guard (``ai_governance.guards.verify_result``) then checks every claim against its evidence. Findings are
  rules over the stored results (coverage, bridge, staleness, breaches, unbound drivers, missing analyses). The
  recommendation is null — abstention — whenever the baseline is not VALIDATED. No language model runs here; when the
  agent itself runs (P1, explicit owner request), this pack is its only numeric evidence.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.ai_governance import contracts, guards

from . import drivers as DR
from . import service as SV
from . import store

AGENT_ID = "ff.fpa.scenario_challenger"
PROMPT_KEY = "budgeting_fpa/ff_scenario_challenger"
PROMPT_FILE = Path(__file__).with_name("scenario_challenger_prompt.md")


def _err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def draft_prompt(tenant_id: str, user_id: str, reason: str) -> dict[str, Any]:
    if not tenancy.is_org_admin(user_id, tenant_id):
        raise _err(
            403,
            "ACCESS_DENIED",
            "Only an administrator of this organisation drafts a prompt revision.",
        )
    from auto_ontology.server.ai_governance import revisions  # noqa: PLC0415

    r = revisions.create_draft(
        tenant_id,
        PROMPT_KEY,
        PROMPT_FILE.read_text(),
        user_id,
        reason
        or "Scenario Simulation spec 01 §10.2 Scenario Challenger prompt (draft).",
    )
    return {
        "revision_id": r["id"],
        "prompt_key": PROMPT_KEY,
        "revision": r["revision"],
        "status": r["status"],
        "sha256": r["body_sha256"],
        "policy_findings": r.get("policy_findings") or [],
        "note": "A draft: it is evaluated, reviewed by a second person and activated in Admin → Prompts, never here.",
    }


def _fmt(v: float | None, unit: str) -> str:
    if v is None:
        return "unavailable"
    if unit == "percent":
        return f"{v:.1f}%"
    return f"{v / 1e6:,.1f} million"


def challenge(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    s = SV.scope(tenant_id, user_id, "fpa:scenario:preview")
    SV._need_group(s, "A scenario challenge")  # noqa: SLF001
    cmp = SV.compare(
        tenant_id,
        user_id,
        {"items": body.get("items") or [], "baseline_id": body.get("baseline_id")},
    )
    bl = cmp["baseline"]
    ccy = cmp["currency"]
    evidence: list[dict[str, Any]] = []
    eid: dict[tuple[str, str], str] = {}
    for col in cmp["columns"]:
        for k in col["kpis"]:
            v = (k.get("scenario") or k["baseline"])["covered"]
            if v is None or k["kpi"] not in (
                "revenue",
                "ebitda",
                "net_profit",
                "closing_cash",
                "min_closing_cash",
            ):
                continue
            i = f"E{len(evidence) + 1}"
            eid[(col["key"], k["kpi"])] = i
            evidence.append(
                {
                    "id": i,
                    "kind": "calculation",
                    "authority": "engine",
                    "tenant_id": tenant_id,
                    "currency": ccy,
                    "text": f"{col['label']}: {k['label']} {k['window_label']} = "
                    f"{_fmt(v, k['unit'])} {ccy} (result {col['result_hash'][:12]})",
                    "ref": f"{col['key']}#{k['kpi']}",
                }
            )
    base_key = cmp["columns"][0]["key"]
    claims: list[contracts.Claim] = []
    for col in cmp["columns"][1:]:
        for kpi in ("ebitda", "min_closing_cash"):
            a, b = eid.get((col["key"], kpi)), eid.get((base_key, kpi))
            if not a or not b:
                continue
            ka = next(x for x in col["kpis"] if x["kpi"] == kpi)
            claims.append(
                contracts.Claim(
                    id=f"C{len(claims) + 1}",
                    evidence=[a, b],
                    value_class="scenario",
                    currency=ccy,
                    statement=f"{col['label']}: {ka['label']} {ka['window_label']} {_fmt(ka['scenario']['covered'], 'c')} "
                    f"{ccy} against {_fmt(ka['baseline']['covered'], 'c')} {ccy} on the baseline.",
                )
            )
    findings: list[str] = []
    if bl["coverage"] != "COMPLETE":
        findings.append(
            f"FY{bl['fiscal_year']} is only partly covered ({cmp['window_label']}): full-year totals and "
            "the December position are unavailable; no scenario can be judged on a full year."
        )
    if bl["basis"] == "QUALIFIED_PLANNING_BRIDGE":
        findings.append(
            f"The baseline is a working estimate ({bl['source_plan_id']}, {bl['source_plan_status']}), not "
            "a released outlook: every comparison inherits its assumptions."
        )
    if cmp["stale"].get("stale"):
        findings.append(
            f"The baseline is stale ({cmp['stale']['reason']}): rebase before deciding."
        )
    for col in cmp["columns"][1:]:
        if col.get("breaches"):
            findings.append(
                f"{col['label']} breaches {', '.join(col['breaches'])}: valid as an analysis, not feasible "
                "as a plan."
            )
        if not col["engine_valid"]:
            findings.append(
                f"{col['label']} does not tie out (P&L/BS/CF checks): its figures are not usable."
            )
    row = SV.BL.get_row(tenant_id, bl["id"])
    cat = DR.catalog(tenant_id, s, SV.BL.frozen_input(row), None, ccy)
    unbound = sorted(
        {d["business_name"] for d in cat if d["binding_status"] == "UNBOUND"}
    )
    if unbound:
        findings.append(
            f"{len(unbound)} register drivers are not engine-bound (e.g. {', '.join(unbound[:4])}): their "
            "effect is only simulated through the bound drivers they inform; ask whether those moves are "
            "consistent."
        )
    keys = [(c["scenario_id"], c["revision"]) for c in cmp["columns"][1:]]
    analysed = store.q(
        "SELECT DISTINCT scenario_id, revision, mode FROM fpa_scenario_run WHERE tenant_id=%s AND "
        "mode IN ('SENSITIVITY','TWO_WAY','STRESS','MONTE_CARLO') AND scenario_id = ANY(%s)",
        (tenant_id, [k[0] for k in keys]),
    )
    for sid, rev in keys:
        modes = {
            a["mode"]
            for a in analysed
            if a["scenario_id"] == sid and a["revision"] == rev
        }
        if not modes & {"MONTE_CARLO", "STRESS"}:
            findings.append(
                f"{sid} r{rev}: no stress test or Monte Carlo run is recorded — its downside is untested."
            )
    if len(keys) > 1:
        findings.append(
            "The highest EBITDA is not by itself the best scenario: weigh cash headroom, constraints and "
            "the evidence behind each assumption."
        )
    abstain = bl["status"] != "VALIDATED" or bool(cmp["stale"].get("stale"))
    out = contracts.ScenarioChallenge(
        scenario_run_refs=[
            f"{c['key']}#{c['result_hash'][:16]}" for c in cmp["columns"]
        ],
        tradeoffs=claims,
        feasibility_check_refs=[f"{c['key']}#constraints" for c in cmp["columns"][1:]],
        counterarguments=findings,
        recommendation_or_abstain=None,
    )
    ver = guards.verify_result(
        AGENT_ID,
        out,
        evidence,
        {"tenant_id": tenant_id, "cutoff": bl["actuals_cutoff"]},
    )
    with store.tx() as cur:
        store.event(
            cur,
            tenant_id,
            "simulation_challenge_prepared",
            actor_type="system",
            actor_id="simulation.challenge_pack",
            on_behalf_of=user_id,
            correlation_id=f"sim-baseline:{bl['id']}",
            origin_service="simulation",
            payload={
                "baseline": bl["id"],
                "columns": [c["key"] for c in cmp["columns"]],
                "claims": len(claims),
                "verification": ver["status"],
                "abstain": abstain,
                "llm": False,
            },
        )
    return {
        "agent_id": AGENT_ID,
        "mode": "DETERMINISTIC_PACK",
        "ai_generated": False,
        "llm_run": None,
        "note": "No language model ran: every figure is an engine result cited by evidence id; the findings are "
        "rule-based. The Scenario Challenger agent (draft, P1) would receive this pack as its only "
        "numeric evidence.",
        "baseline_ref": bl["id"],
        "assessment_scope": cmp["scope"],
        "output": out.model_dump(),
        "evidence": evidence,
        "verification": ver,
        "recommendation_or_null": None,
        "abstention_reason": (
            "The baseline is not VALIDATED (" + "; ".join(bl["limitations"][:2]) + ")"
            if abstain
            else "A recommendation is a person's decision in Work."
        ),
        "questions_for_head_of_fpa": [
            "Which version should bridge Nov–Dec 2026 until an outlook is released?",
            "Are the price and volume moves consistent with the register drivers they rest on?",
            "Which constraint breaches are acceptable for a draft target, and who signs them off?",
        ],
        "is_official_forecast": False,
        "is_approved_target": False,
    }
