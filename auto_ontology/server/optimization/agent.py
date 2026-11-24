"""The Optimization Advisor's governed inputs (spec 02 §10; slice O5). No language model produces a number here.

- ``draft_prompts``: the spec's three prompts — Optimization Advisor (§10.3), Decision Challenger (§10.4) and Decision
  Brief (§10.5) — are created as immutable **draft** revisions in the existing prompt library
  (``ai_governance.revisions.create_draft``). Activation keeps the library's evaluation and four-eyes rules; the
  advisor is ``decision_critical`` (no silent fallback). Only an organisation administrator drafts.
- ``brief``: a deterministic advisor pack for one candidate. Every figure of the verified result becomes an evidence
  item; the claims cite them and the platform's output guard (``ai_governance.guards.verify_result``) checks each
  claim against its evidence. Findings are rules over the stored run. ``recommendation_or_null`` is null whenever
  the option is qualified (provisional bridge, partial year, group not certified) or not verified: a recommendation
  is the decision owner's, in Work. Background agents never call Text-to-SQL; nothing here reads a database through
  a model.
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server import tenancy
from auto_ontology.server.ai_governance import contracts, guards

from . import common, registry, service, store

AGENT_ID = "ff.fpa.optimization_advisor"
PROMPTS = (
    ("budgeting_fpa/ff_optimization_advisor", "spec 02 §10.3 Optimization Advisor"),
    ("budgeting_fpa/ff_optimization_challenge", "spec 02 §10.4 Decision Challenger"),
    ("budgeting_fpa/ff_optimization_decision_brief", "spec 02 §10.5 Decision Brief"),
)


def draft_prompts(tenant_id: str, user_id: str, reason: str) -> dict[str, Any]:
    common.require_enabled()
    if not tenancy.is_org_admin(user_id, tenant_id):
        raise common.err(
            403,
            "ACCESS_DENIED",
            "Only an administrator of this organisation drafts a prompt revision.",
        )
    from auto_ontology.server.ai_governance import revisions  # noqa: PLC0415

    out = []
    for key, what in PROMPTS:
        r = revisions.create_draft(
            tenant_id,
            key,
            revisions.shipped_body(key),
            user_id,
            reason or f"Decision Optimization {what} prompt (draft).",
        )
        out.append(
            {
                "revision_id": r["id"],
                "prompt_key": key,
                "revision": r["revision"],
                "status": r["status"],
                "sha256": r["body_sha256"],
                "policy_findings": r.get("policy_findings") or [],
            }
        )
    return {
        "agent_id": AGENT_ID,
        "drafts": out,
        "note": "Drafts: evaluated, reviewed by a second person and activated in Admin → Prompts, never here.",
    }


def _m(v: float | None, ccy: str) -> str:
    return "unavailable" if v is None else f"{v / 1e6:,.1f} million"


def brief(
    tenant_id: str, user_id: str, cid: str, *, record: bool = True
) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    common.need_group(s, "An optimization brief")
    c = service._candidate(tenant_id, cid)  # noqa: SLF001
    run = service.get_run(tenant_id, user_id, c["run_id"])
    ccy = run.get("currency") or common.ccy(tenant_id)
    v = c["verified"]
    evidence: list[dict[str, Any]] = []
    claims: list[contracts.Claim] = []

    def ev(text: str, ref: str) -> str:
        i = f"E{len(evidence) + 1}"
        evidence.append(
            {
                "id": i,
                "kind": "calculation",
                "authority": "engine",
                "tenant_id": tenant_id,
                "currency": ccy,
                "text": text,
                "ref": ref,
            }
        )
        return i

    o = v["objectives"]
    t = v["lever_totals"]
    last = run["result"]["horizon"]["objective_month"]
    e_cash_c = ev(
        f"Option {c['candidate_key']}: group net cash at {last} = {_m(o['max_net_cash_end']['candidate'], ccy)} "
        f"{ccy} (receipt {c['receipt_hash'][:12]})",
        f"{cid}#net_cash_end",
    )
    e_cash_b = ev(
        f"No action: group net cash at {last} = {_m(o['max_net_cash_end']['baseline'], ccy)} {ccy}",
        f"{cid}#net_cash_end_baseline",
    )
    e_capex = ev(
        f"Option {c['candidate_key']}: capex deferred {_m(t['capex_defer'], ccy)} {ccy}",
        f"{cid}#capex_defer",
    )
    e_opex = ev(
        f"Option {c['candidate_key']}: discretionary opex reduced {_m(t['discretionary_opex_reduce'], ccy)} {ccy}",
        f"{cid}#opex_reduce",
    )
    e_ebitda = ev(
        f"Option {c['candidate_key']}: EBITDA change over {v['window_label']} "
        f"{_m(o['min_ebitda_disruption']['candidate'], ccy)} {ccy}",
        f"{cid}#ebitda_change",
    )
    claims.append(
        contracts.Claim(
            id="C1",
            evidence=[e_cash_c, e_cash_b],
            value_class="calculation",
            currency=ccy,
            statement=f"Group net cash at {last} is {_m(o['max_net_cash_end']['candidate'], ccy)} {ccy} with "
            f"this option against {_m(o['max_net_cash_end']['baseline'], ccy)} {ccy} with no action.",
        )
    )
    claims.append(
        contracts.Claim(
            id="C2",
            evidence=[e_capex, e_opex],
            value_class="calculation",
            currency=ccy,
            statement=f"The option defers {_m(t['capex_defer'], ccy)} {ccy} of capex and reduces "
            f"{_m(t['discretionary_opex_reduce'], ccy)} {ccy} of discretionary opex.",
        )
    )
    impacts = [
        contracts.Claim(
            id="I1",
            evidence=[e_ebitda],
            value_class="calculation",
            currency=ccy,
            statement=f"EBITDA moves by {_m(o['min_ebitda_disruption']['candidate'], ccy)} {ccy} over "
            f"{v['window_label']}.",
        )
    ]
    risks: list[str] = []
    rc = c["receipt"]
    if "PROVISIONAL_BRIDGE" in run["result"].get("qualifications", []):
        risks.append(
            "The baseline bridges the cutoff with a working estimate, not a released outlook: every figure is "
            "conditional."
        )
    if "FY_PARTIAL_COVERAGE" in run["result"].get("qualifications", []):
        risks.append(
            f"The fiscal year is only partly modelled ({v['window_label']}): no full-year figure and no December "
            "position; deferrals beyond the last modelled month were refused, not hidden."
        )
    if "FIN_GROUP_CONSOLIDATION" in rc["qualifications"]:
        risks.append("Group figures carry no intercompany eliminations: NOT_CERTIFIED.")
    risks.append(
        "Financially feasible only: operational feasibility (contracts, safety, production) is not certified."
    )
    if c["dominated_by"]:
        risks.append(
            f"Another verified option ({c['dominated_by']}) is at least as good on every objective."
        )
    if not (run["result"]["definition"].get("scenario_ref")):
        risks.append(
            "No downside scenario is pinned: the option is untested under stress (pin a scenario revision and "
            "solve again)."
        )
    if run["freshness"]["stale"]:
        risks.append(f"Stale: {run['freshness']['reason']}.")
    missing = list(rc["hard_failures"]) + [
        q for q in rc["qualifications"] if q not in ("OPS_PRODUCTION_MIN",)
    ]
    out = contracts.OptimizationAdvice(
        problem_ref=f"{run['problem_id']}@r{run['revision']}",
        baseline_ref=run["baseline_id"],
        verified_facts=claims,
        candidate_refs=[x["candidate_id"] for x in run["candidates"]],
        comparative_impacts=impacts,
        risk_flags=risks,
        missing_evidence=missing,
        recommendation_or_null=None,
        required_human_actions=[
            "The decision owner (Head of FP&A) accepts it as a target input, requests a revision or rejects it "
            "in the Task Cockpit.",
            "A W01 target proposal referencing it still passes the W01 G1 gate.",
        ],
        source_refs=[
            run["run_id"],
            c["candidate_hash"],
            c["receipt_hash"],
            run["input_hash"],
        ],
    )
    ver = guards.verify_result(
        AGENT_ID,
        out,
        evidence,
        {"tenant_id": tenant_id},
    )
    if record:  # a person asked for it; a widget refresh reads without writing
        with store.tx() as cur:
            store.event(
                cur,
                tenant_id,
                "optimization_advice_prepared",
                actor_type="system",
                actor_id="optimization.advisor_pack",
                on_behalf_of=user_id,
                correlation_id=f"opt-run:{run['run_id']}",
                origin_service="optimization",
                payload={
                    "candidate": cid,
                    "claims": len(claims) + len(impacts),
                    "verification": ver["status"],
                    "llm": False,
                    "project": run["project_id"],
                },
            )
    abstain = (
        c["status"] != "VERIFIED"
        or bool(rc["qualifications"])
        or run["freshness"]["stale"]
    )
    return {
        "agent_id": AGENT_ID,
        "mode": "DETERMINISTIC_PACK",
        "ai_generated": False,
        "llm_run": None,
        "note": "No language model ran: every figure is a verified engine result cited by evidence id; the findings "
        "are rule-based. The Optimization Advisor (draft, P1) would receive this pack as its only numeric evidence.",
        "candidate": {
            "id": cid,
            "key": c["candidate_key"],
            "status": c["status"],
            "objective": (registry.OBJECTIVES.get(c["objective"]) or {}).get("label"),
        },
        "output": out.model_dump(),
        "evidence": evidence,
        "verification": ver,
        "recommendation_or_null": None,
        "abstention_reason": (
            "Cannot recommend yet: " + "; ".join(risks[:2])
            if abstain
            else "A recommendation is the decision owner's, in Work."
        ),
        "brief_text": service._brief_text(
            c, service._run_row(tenant_id, c["run_id"]), ccy
        ),  # noqa: SLF001
        "is_official": False,
    }
