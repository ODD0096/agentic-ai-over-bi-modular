"""Run a module's eval cases for one organisation and write a report.

Case kinds (modules/<id>/evals/cases.yaml):
  figure    a dashboard figure equals an independent query on the contract
            {id, kind: figure, dashboard, tile, label, expected_sql, column?, tolerance?, period?}
  analysis  a tile's analysis is grounded (every figure in the rows) and the judge scores it on the module's rubric
            {id, kind: analysis, dashboard, tile, period?}
  engine, review, agent, tool_policy, agent_llm
            typed agent cases (Step 03): run by the adapter in ``agent_cases.py``, deterministically and without a
            tenant or a model; ``agent_llm`` cases are LLM-graded and only run with ``--llm``.

    python -m modules._platform.evals.run credit_risk --tenant sahra_gulf_bank [--out results.json]
    python -m modules._platform.evals.run budgeting_fpa --ci          # the deterministic subset, no tenant, no model
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from modules._platform import registry
from modules._platform.evals import agent_cases
from modules._platform.providers import structured


class Score(BaseModel):
    scores: dict[str, int] = Field(description="Each rubric criterion scored 1-5")
    comment: str = Field(description="One sentence")


def _tenant(tenant_id: str) -> Any:
    from auto_ontology.server import tenancy  # noqa: PLC0415

    t = next((x for x in tenancy.all_tenants() if x.tenant_id == tenant_id), None)
    if t is None:
        raise SystemExit(f"No organisation {tenant_id!r}")
    return t


def run_figure(t: Any, case: dict[str, Any], mod: Any = None) -> dict[str, Any]:
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

    pack = D.pack_for(t)
    period = case.get("period") or D.default_period(pack)
    dash = D.dashboard(t, case["dashboard"], period, {})
    tile = next(x for x in dash["tiles"] if x["id"] == case["tile"])
    row = next((r for r in tile["rows"] if str(r.get("label")) == case["label"]), None) if case.get("label") else (tile["rows"] or [None])[0]
    if row is None:
        return {"pass": False, "detail": f"no row {case.get('label')!r} on the tile"}
    got = float(row[case.get("column", "value")])
    values = D.tile_values(t, pack, period, {})
    # the expected query reads the module's contract: the organisation's binding and the module's shared CTEs first
    shared = mod.shared_sql(t.tenant_id) if mod is not None else (pack.get("with") or "")
    exp_rows = D.tenantdb.query(t.catalog_database, D.render(D.with_shared({"with": shared}, case["expected_sql"]), values))
    exp = float(list(exp_rows[0].values())[0])
    tol = float(case.get("tolerance", 1e-6))
    ok = abs(got - exp) <= tol * max(1.0, abs(exp))
    return {"pass": ok, "got": got, "expected": exp}


def run_analysis(t: Any, case: dict[str, Any], rubric: dict[str, Any]) -> dict[str, Any]:
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
    from auto_ontology.server.packs import insights  # noqa: PLC0415

    pack = D.pack_for(t)
    period = case.get("period") or D.default_period(pack)
    # written fresh with the module's current prompts (not a saved analysis)
    dash = D.dashboard(t, case["dashboard"], period, {})
    tile = next(x for x in dash["tiles"] if x["id"] == case["tile"])
    raw = next(x for d in pack["dashboards"] if d["id"] == case["dashboard"] for x in d["tiles"] if x["id"] == case["tile"])
    extra = insights.extra_evidence(t, raw, D.tile_values(t, pack, period, {}), pack)
    a = insights.generate(t, dash, tile, "the whole organisation", "en", "", extra)
    texts = [a["headline"], *a["findings"], *a["actions"]]
    grounded = all(x["grounded"] for x in texts)
    judge = structured(None, [
        {"role": "system", "content": "You judge a finance tile analysis against a rubric. Score each criterion 1-5.\n"
                                      + json.dumps(rubric.get("criteria", {}), ensure_ascii=False)},
        {"role": "user", "content": json.dumps({"evidence": a["evidence"], "headline": a["headline"]["text"],
                                                "findings": [f["text"] for f in a["findings"]],
                                                "actions": [f"{x['owner']}: {x['text']}" for x in a["actions"]]}, ensure_ascii=False)},
    ], Score)
    bar = float(rubric.get("pass_mean", 4.0))
    mean = sum(judge.scores.values()) / len(judge.scores) if judge and judge.scores else 0.0
    return {"pass": grounded and mean >= bar, "grounded": grounded, "mean": round(mean, 2),
            "scores": judge.scores if judge else {}, "comment": judge.comment if judge else "no judge answer"}


def run(module_id: str, tenant_id: str | None, *, ci: bool = False, llm: bool = False) -> dict[str, Any]:
    """A module's cases. ``ci``: only the deterministic typed kinds (no tenant, no model)."""
    mod = registry.get(module_id)
    if mod is None:
        raise SystemExit(f"No module {module_id!r}")
    t = None if ci else _tenant(tenant_id or "")
    rubric = mod.rubric()
    results = []
    for case in mod.eval_cases():
        t0 = time.time()
        kind = case.get("kind")
        if kind in ("figure", "analysis"):
            if ci:
                continue
            try:
                r = run_figure(t, case, mod) if kind == "figure" else run_analysis(t, case, rubric)
            except Exception as exc:  # noqa: BLE001 — a case that errors fails, the run goes on
                r = {"pass": False, "error": str(exc)[:300]}
            r = {"id": case["id"], "kind": kind, **r}
        else:
            r = agent_cases.run_case(case, module_path=mod.path, llm=llm)
        results.append({**r, "seconds": round(time.time() - t0, 1)})
    counted = [r for r in results if not r.get("skipped")]
    passed = sum(1 for r in counted if r["pass"])
    return {"module": module_id, "tenant": tenant_id, "at": datetime.now(timezone.utc).isoformat(),
            "passed": passed, "total": len(counted), "skipped": len(results) - len(counted), "results": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module")
    ap.add_argument("--tenant")
    ap.add_argument("--ci", action="store_true", help="only the deterministic typed cases (no tenant, no model)")
    ap.add_argument("--llm", action="store_true", help="also run the LLM-graded agent cases")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    if not args.ci and not args.tenant:
        ap.error("--tenant is required unless --ci")
    report = run(args.module, args.tenant, ci=args.ci, llm=args.llm)
    text = json.dumps(report, indent=1, default=str)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
    print(f"{report['module']} on {report['tenant'] or 'CI subset'}: {report['passed']}/{report['total']} passed"
          f" ({report['skipped']} skipped)")
    for r in report["results"]:
        mark = "SKIP" if r.get("skipped") else "PASS" if r["pass"] else "FAIL"
        print(f"  {mark}  {r['id']}  {({k: v for k, v in r.items() if k not in ('id', 'pass')})}")
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
