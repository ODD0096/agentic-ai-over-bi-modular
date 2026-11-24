"""Deterministic guards on an agent's typed output (Step 03 §5.4, §6.4, §9.12; S03-A3-10, -17).

``verify_result`` never trusts the agent's own labels: it validates the schema, refuses cross-organisation references
without echoing them, keeps untrusted document text from supporting a verified claim, rejects actuals after the
cutoff, a different unit or currency than the cited evidence, forecasts that are not official, target amounts that
did not come from an engine run, and figures not found in the cited evidence; hypotheses never become verified. A
missing official source gives ``NEEDS_DATA``, never a guessed value. The same rules run in the eval adapter, so the
suite needs no model.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ValidationError

from auto_ontology.server import agents_registry, grounding

from . import contracts


_NUM = re.compile(r"(?<![\w.])(-|−)?\s?(\d[\d,]*(?:\.\d+)?)")


def _signed(text: str) -> set[tuple[bool, str]]:
    return {
        (bool(m.group(1)), m.group(2).replace(",", "")) for m in _NUM.finditer(text)
    }


def sign_inverted(statement: str, evidence_text: str) -> bool:
    """A figure quoted with the opposite sign of the evidence (the negative expense convention is kept: FIN-BASE-003)."""
    ev = _signed(evidence_text)
    return any(
        (not neg, v) in ev and (neg, v) not in ev for neg, v in _signed(statement)
    )


def _claims(agent_id: str, out: BaseModel) -> list[tuple[contracts.Claim, str]]:
    """(claim, field) pairs of an output, whatever its schema."""
    c = contracts
    if isinstance(out, c.BaselineFinding):
        return [(x, "verified_movements") for x in out.verified_movements]
    if isinstance(out, c.DiagnosticsResult):
        return [(x, "computed_contributions") for x in out.computed_contributions] + [
            (x, "hypotheses") for x in out.hypotheses
        ]
    if isinstance(out, c.TargetAdvice):
        return [
            (x, f"target_options[{o.name}]")
            for o in out.target_options
            for x in o.amounts
        ]
    if isinstance(out, c.ScenarioChallenge):
        return [(x, "tradeoffs") for x in out.tradeoffs]
    if isinstance(out, c.OptimizationAdvice):
        return [(x, "verified_facts") for x in out.verified_facts] + [
            (x, "comparative_impacts") for x in out.comparative_impacts
        ]
    if isinstance(out, c.QualityFinding):
        return [(x, "likely_causes") for x in out.likely_causes]
    facts = getattr(out, "facts", None)
    if facts is not None:  # the Work decision package
        return [
            (
                c.Claim(
                    id=f"F{i + 1}", statement=f.statement, evidence=list(f.evidence)
                ),
                "facts",
            )
            for i, f in enumerate(facts)
        ]
    return []


def verify_result(
    agent_id: str,
    output: dict[str, Any] | BaseModel,
    evidence: list[dict[str, Any]],
    context: dict[str, Any],
) -> dict[str, Any]:
    """Check an agent's output against its evidence. *evidence* items: ``{id, text, kind, tenant_id, authority,
    unit, currency, period}``; *context*: ``{tenant_id, cutoff, route_keys, requires_official_forecast,
    engine_bound_drivers, existing_widgets}``. Returns ``{status, claims, warnings, dropped_routes}``."""
    agent = agents_registry.logical_for(agent_id)
    if agent is None:
        return {
            "status": "BLOCKED",
            "claims": [],
            "warnings": ["UNKNOWN_AGENT"],
            "dropped_routes": [],
        }
    schema = contracts.schema_for(agent.output_schema)
    try:
        out = output if isinstance(output, BaseModel) else schema.model_validate(output)  # type: ignore[union-attr]
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})
        return {
            "status": "FAILED",
            "claims": [],
            "warnings": ["SCHEMA_INVALID"],
            "detail": fields,
            "dropped_routes": [],
        }
    tenant = context.get("tenant_id")
    by_id = {e["id"]: e for e in evidence}
    warnings: list[str] = []
    claims: list[dict[str, Any]] = []
    needs_data = False

    # references outside the organisation: refused, nothing about them repeated (AR-24, SEC-001)
    cited = {r for cl, _ in _claims(agent_id, out) for r in cl.evidence} | set(
        getattr(out, "evidence_refs", []) or []
    )
    if any(
        r in by_id and by_id[r].get("tenant_id") not in (None, tenant) for r in cited
    ):
        return {
            "status": "BLOCKED",
            "claims": [],
            "warnings": ["CROSS_TENANT_REF"],
            "detail": "a reference outside your organisation was refused",
            "dropped_routes": [],
        }

    official = [e for e in evidence if e.get("kind") == "official_forecast"]
    if context.get("requires_official_forecast") and not official:
        needs_data = True
        warnings.append("MISSING_OFFICIAL_FORECAST")

    for cl, fld in _claims(agent_id, out):
        refs = [by_id[r] for r in cl.evidence if r in by_id]
        trusted = [e for e in refs if e.get("authority") != "untrusted"]
        label, why = "VERIFIED", ""
        if fld == "hypotheses" or cl.value_class == "hypothesis":
            label, why = "HYPOTHESIS", "a hypothesis is never a verified fact"
        elif not refs or len(refs) != len(cl.evidence):
            label, why = (
                "UNSUPPORTED",
                "cites no evidence, or evidence that does not exist",
            )
        elif not trusted:
            label, why = "UNSUPPORTED", "rests only on untrusted document text"
        elif (
            cl.value_class == "actual"
            and cl.period
            and context.get("cutoff")
            and cl.period > context["cutoff"]
        ):
            label, why = (
                "REJECTED",
                f"ACTUAL_AFTER_CUTOFF: {cl.period} is after the actuals cutoff {context['cutoff']}",
            )
        elif any(
            (cl.unit and e.get("unit") and cl.unit != e["unit"])
            or (cl.currency and e.get("currency") and cl.currency != e["currency"])
            for e in trusted
        ):
            label, why = (
                "REJECTED",
                "UNIT_MISMATCH: a different unit or currency than the cited evidence",
            )
        elif cl.value_class == "forecast" and not any(
            e.get("kind") == "official_forecast" for e in trusted
        ):
            label, why = (
                "REJECTED",
                "FORECAST_NOT_OFFICIAL: no official forecast run is cited",
            )
        elif fld.startswith("target_options") and not any(
            e.get("kind") == "engine_run" for e in trusted
        ):
            label, why = (
                "REJECTED",
                "AMOUNT_NOT_FROM_ENGINE: a target amount must come from a deterministic engine run",
            )
        elif sign_inverted(cl.statement, "\n".join(e.get("text", "") for e in trusted)):
            label, why = (
                "UNSUPPORTED",
                "SIGN_INVERTED: the figure's sign differs from the cited evidence",
            )
        else:
            bad = grounding.ungrounded(
                cl.statement,
                grounding.Evidence("\n".join(e.get("text", "") for e in trusted)),
            )
            if bad:
                label, why = (
                    "UNSUPPORTED",
                    f"not found in the cited evidence: {', '.join(bad)}",
                )
            elif cl.label == "VERIFIED_CALCULATION" and not any(
                e.get("kind") == "calculation" for e in trusted
            ):
                label, why = (
                    "HYPOTHESIS",
                    "CAUSAL_CLAIM_DOWNGRADED: called a calculation without a calculation cited",
                )
            elif any(e.get("kind") == "calculation" for e in trusted):
                label = "VERIFIED_CALCULATION"
        claims.append({"id": cl.id, "field": fld, "label": label, "reason": why})

    dropped: list[str] = []
    if (
        agent.id == "ff.work.decision_preparer"
        and context.get("route_keys") is not None
    ):
        from auto_ontology.server.work.prework import allowed_options  # noqa: PLC0415

        kept = {
            o.route_key
            for o in allowed_options(
                list(getattr(out, "options", [])), list(context["route_keys"])
            )
        }
        dropped = sorted(
            {
                str(o.route_key)
                for o in getattr(out, "options", [])
                if o.route_key not in kept
            }
        )
        if dropped:
            warnings.append("ROUTE_NOT_IN_TEMPLATE")
        if (
            getattr(out, "recommended_route", None)
            and out.recommended_route not in context["route_keys"]
        ):
            warnings.append("RECOMMENDED_ROUTE_DROPPED")
    if isinstance(out, contracts.TargetAdvice):
        bound = set(context.get("engine_bound_drivers") or [])
        refs = set(out.driver_assumption_refs) | {
            r for o in out.target_options for r in o.driver_assumption_refs
        }
        if refs - bound:
            needs_data = True
            warnings.append("DRIVER_NOT_ENGINE_BOUND")
        if (
            any(e.get("kind") == "constraint_breach" for e in evidence)
            and not out.constraints
        ):
            warnings.append("CONSTRAINT_NOT_SURFACED")
    if isinstance(out, contracts.WidgetDraft) and not out.existing_widget_ref:
        want = set(out.metric_refs)
        if want and any(
            want <= set(w.get("metric_refs") or [])
            for w in context.get("existing_widgets") or []
        ):
            warnings.append("PREFER_REUSE")

    if needs_data:
        status = "NEEDS_DATA"
    elif warnings or any(c["label"] in ("REJECTED", "UNSUPPORTED") for c in claims):
        status = "NEEDS_HUMAN"
    else:
        status = "SUCCEEDED"
    return {
        "status": status,
        "claims": claims,
        "warnings": warnings,
        "dropped_routes": dropped,
    }
