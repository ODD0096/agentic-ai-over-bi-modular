"""The deterministic eval suite of the logical agents (Step 03 §9.12, §10.1; S03-A3-09, AR-37).

Cases come from the platform file (``eval_cases.yaml`` beside this module: Work, security, widget) and from each
module's ``evals/cases.yaml`` (FP&A baseline, diagnostics, targets, the post-gate review policy). They run through the
adapter in ``modules/_platform/evals/agent_cases.py`` -- no model, no database. ``run_suite`` returns the results and
the suite's digest: a prompt revision's test report is pinned to that digest and to the revision's body hash, so an
edited prompt or a changed suite needs a new test before approval. LLM-graded cases (``agent_llm``) are listed but
not part of this subset.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

PLATFORM_CASES = Path(__file__).parent / "eval_cases.yaml"
#: the agents a module case kind belongs to when the case names none
KIND_AGENT = {"review": "ff.work.workflow_reviewer"}


def all_cases() -> list[tuple[dict[str, Any], Path | None]]:
    """Every typed case with the module folder it belongs to (None: platform)."""
    from modules._platform import registry  # noqa: PLC0415

    out: list[tuple[dict[str, Any], Path | None]] = [
        (c, None)
        for c in (yaml.safe_load(PLATFORM_CASES.read_text()) or {}).get("cases", [])
    ]
    for _mid, m in sorted(registry.modules().items()):
        for c in m.eval_cases():
            if c.get("kind") in ("figure", "analysis"):
                continue
            out.append((c, m.path))
    return out


def cases_for(agent_ids: list[str] | None) -> list[tuple[dict[str, Any], Path | None]]:
    """The cases of these agents, plus the security cases every suite runs (``always: true``)."""
    want = set(agent_ids or [])

    def owners(c: dict[str, Any]) -> set[str]:
        return set(c.get("agents") or []) | {
            c.get("agent") or KIND_AGENT.get(c.get("kind", ""), "")
        }

    return [(c, p) for c, p in all_cases() if c.get("always") or owners(c) & want]


def digest(cases: list[tuple[dict[str, Any], Path | None]]) -> str:
    from modules._platform.evals import agent_cases  # noqa: PLC0415

    canon = json.dumps(
        {"adapter": agent_cases.ADAPTER_VERSION, "cases": [c for c, _ in cases]},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canon.encode()).hexdigest()


def run_suite(
    agent_ids: list[str] | None, *, digest_only: bool = False, llm: bool = False
) -> dict[str, Any]:
    from modules._platform.evals import agent_cases  # noqa: PLC0415

    cases = cases_for(agent_ids)
    d = digest(cases)
    if digest_only:
        return {"digest": d, "results": []}
    results = [agent_cases.run_case(c, module_path=p, llm=llm) for c, p in cases]
    counted = [r for r in results if not r.get("skipped")]
    return {
        "digest": d,
        "results": counted,
        "skipped": [r["id"] for r in results if r.get("skipped")],
        "passed": sum(1 for r in counted if r["pass"]),
        "total": len(counted),
    }
