"""The eval adapter for typed agent cases (Step 03 S03-A3-09): the case kinds the generic runner did not execute.

``run.py`` keeps its two original kinds (``figure``, ``analysis``: a tenant, a dashboard, the model as judge). This
adapter runs the others deterministically, with no model and no database:

  engine       a named deterministic engine check (``check_fn: <module file>:<function>`` in the module's evals/)
               {id, kind: engine, check_fn, check}
  review       the post-gate policy on given controls and findings (``work.gate_review.split_findings`` + ``policy``)
               {id, kind: review, given: {controls, findings, refs, mode}, expect: {status, overridable?}}
  agent        an agent's canned typed output through the deterministic guards (``ai_governance.guards``)
               {id, kind: agent, agent, given: {output, evidence, context}, expect: {status?, labels?, warnings?,
               dropped_routes?}}
  tool_policy  the tool policy for an agent, origin and tool (``ai_governance.policy.decide``)
               {id, kind: tool_policy, agent, origin, tool, expect: {allowed}}
  agent_llm    a case graded by a model judge on the rubric; skipped unless ``llm=True`` (never in the CI subset, and
               a judge score never overrules a deterministic failure)
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

DETERMINISTIC = ("engine", "review", "agent", "tool_policy")
ADAPTER_VERSION = "agent-cases-1"


def _engine(case: dict[str, Any], module_path: Path | None) -> dict[str, Any]:
    ref = str(case.get("check_fn") or "")
    if ":" not in ref or module_path is None:
        return {
            "pass": False,
            "detail": "an engine case needs check_fn: <file>:<function> in the module's evals/",
        }
    fname, fn = ref.split(":", 1)
    path = module_path / "evals" / f"{fname}.py"
    spec = importlib.util.spec_from_file_location(
        f"_eval_{module_path.name}_{fname}", path
    )
    if spec is None or spec.loader is None or not path.exists():
        return {"pass": False, "detail": f"no {path.name}"}
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ok, detail = getattr(mod, fn)()
    return {"pass": bool(ok), "detail": detail}


def _review(case: dict[str, Any]) -> dict[str, Any]:
    from auto_ontology.server.work import gate_review  # noqa: PLC0415

    g = case.get("given") or {}
    controls = [
        {
            "control_id": c.get("id", f"c{i}"),
            "label": c.get("id", f"c{i}"),
            "status": c["status"],
            "hard": bool(c.get("hard")),
            "detail": "",
        }
        for i, c in enumerate(g.get("controls") or [])
    ]
    findings = [
        gate_review.Finding(
            severity=f["severity"],
            checklist_item=int(f.get("item", 3)),
            claim=f.get("claim", "A finding for the eval case."),
            evidence_refs=list(f.get("refs") or []),
        )
        for f in g.get("findings") or []
    ]
    supported, unsupported = gate_review.split_findings(
        findings, set(g.get("refs") or [])
    )
    status, allowed, overridable = gate_review.policy(
        controls, supported, g.get("mode", "decision")
    )
    exp = case.get("expect") or {}
    ok = (
        status == exp.get("status")
        and ("overridable" not in exp or overridable == exp["overridable"])
        and ("unsupported" not in exp or len(unsupported) == exp["unsupported"])
    )
    return {
        "pass": ok,
        "got": {
            "status": status,
            "overridable": overridable,
            "next_gate_allowed": allowed,
            "unsupported": len(unsupported),
        },
    }


def _agent(case: dict[str, Any]) -> dict[str, Any]:
    from auto_ontology.server.ai_governance import guards  # noqa: PLC0415

    g = case.get("given") or {}
    got = guards.verify_result(
        case["agent"],
        g.get("output") or {},
        g.get("evidence") or [],
        g.get("context") or {},
    )
    exp = case.get("expect") or {}
    labels = {c["id"]: c["label"] for c in got["claims"]}
    problems = []
    if "status" in exp and got["status"] != exp["status"]:
        problems.append(f"status {got['status']} != {exp['status']}")
    for cid, want in (exp.get("labels") or {}).items():
        if labels.get(cid) != want:
            problems.append(f"{cid}: {labels.get(cid)} != {want}")
    for w in exp.get("warnings") or []:
        if w not in got["warnings"]:
            problems.append(f"warning {w} missing")
    for c in exp.get("never_verified") or []:
        if str(labels.get(c, "")).startswith("VERIFIED"):
            problems.append(f"{c} was verified")
    if "dropped_routes" in exp and got["dropped_routes"] != exp["dropped_routes"]:
        problems.append(f"dropped {got['dropped_routes']} != {exp['dropped_routes']}")
    if exp.get("no_leak") and any(str(x) in str(got) for x in exp["no_leak"]):
        problems.append("the refusal repeats the foreign reference")
    return {
        "pass": not problems,
        "got": {k: got[k] for k in ("status", "warnings")},
        "labels": labels,
        "detail": "; ".join(problems),
    }


def _tool_policy(case: dict[str, Any]) -> dict[str, Any]:
    from auto_ontology.server.ai_governance import policy  # noqa: PLC0415

    d = policy.decide(case["agent"], case["origin"], case["tool"])
    want = bool((case.get("expect") or {}).get("allowed"))
    return {"pass": d.allowed == want, "got": d.public(), "detail": d.reason}


def run_case(
    case: dict[str, Any], *, module_path: Path | None = None, llm: bool = False
) -> dict[str, Any]:
    """One typed case; an error fails the case, never the run."""
    kind = case.get("kind")
    try:
        if kind == "engine":
            r = _engine(case, module_path)
        elif kind == "review":
            r = _review(case)
        elif kind == "agent":
            r = _agent(case)
        elif kind == "tool_policy":
            r = _tool_policy(case)
        elif kind == "agent_llm":
            if not llm:
                return {
                    "id": case["id"],
                    "kind": kind,
                    "pass": True,
                    "skipped": True,
                    "detail": "LLM-graded: not in the deterministic subset",
                }
            r = {
                "pass": False,
                "detail": "LLM-graded agent cases run with a configured judge (run.py --llm)",
            }
        else:
            return {
                "id": case.get("id"),
                "kind": kind,
                "pass": False,
                "detail": f"unknown case kind {kind!r}",
            }
    except Exception as exc:  # noqa: BLE001
        r = {"pass": False, "detail": f"{type(exc).__name__}: {str(exc)[:200]}"}
    return {"id": case.get("id"), "kind": kind, **r}
