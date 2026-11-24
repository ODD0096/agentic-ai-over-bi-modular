"""Step 01 legacy FP&A dependency manifest (docs/migration/FPA_LEGACY_DEPENDENCY_MAP.md): who uses what.

For every legacy Budgeting & FP&A experience item (Step 01 §2.2) and every asset that must be kept, this lists the
tracked files that reference it — imports, URL deep links, API paths, the module id — so the cutover gates L-01…L-12
are checked against the code, not against a hand-made list. Reads the git index only (``git grep``); writes nothing
but its JSON.

    python scripts/step01/deps.py            # writes docs/data/evidence/step01_fpa_legacy_deps.json, prints markdown
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/data/evidence/step01_fpa_legacy_deps.json"

# (id, item, patterns that reference it, disposition, replacement destination, removal condition)
# Patterns are git-grep extended regexes; the item's own files are excluded from its consumers.
ITEMS: list[dict[str, Any]] = [
    {
        "id": "UX-01",
        "item": "frontend/app/dashboards/planning/",
        "disposition": "DEPRECATE",
        "refs": [r"/dashboards/planning"],
        "own": ["frontend/app/dashboards/planning/"],
        "to": "widget-first Planning & Decision Intelligence dashboard (Step 08)",
        "gate": "parity, deep links and access verified (L-04, L-05, L-09)",
    },
    {
        "id": "UX-02",
        "item": "frontend/app/dashboards/budget-control/",
        "disposition": "DEPRECATE",
        "refs": [r"/dashboards/budget-control"],
        "own": ["frontend/app/dashboards/budget-control/"],
        "to": "Performance & Control → Budget Control widgets",
        "gate": "commitment figures and drill-downs reconcile (L-06)",
    },
    {
        "id": "UX-03",
        "item": "frontend/app/dashboards/actuals-variance/",
        "disposition": "DEPRECATE",
        "refs": [r"/dashboards/actuals-variance"],
        "own": ["frontend/app/dashboards/actuals-variance/"],
        "to": "Performance & Control → Performance / Diagnostics",
        "gate": "parity, variance-case links, permissions",
    },
    {
        "id": "UX-04",
        "item": "frontend/app/dashboards/peer-benchmarking/",
        "disposition": "DEPRECATE",
        "refs": [r"/dashboards/peer-benchmarking"],
        "own": ["frontend/app/dashboards/peer-benchmarking/"],
        "to": "peer widgets / specialist view",
        "gate": "peer review, evidence and access kept",
    },
    {
        "id": "UX-05",
        "item": "frontend/components/fpa/Overview.tsx (FP&A All dashboards)",
        "disposition": "DEPRECATE",
        "refs": [r"fpa/Overview['\"]"],
        "own": ["frontend/components/fpa/Overview.tsx"],
        "to": "shared All dashboards (packs/AllDashboards.tsx) + Widget Library",
        "gate": "the CLAUDE.md hard rule keeps All dashboards first for every organisation (L-04)",
    },
    {
        "id": "UX-06",
        "item": "frontend/components/fpa/HomeBlocks.tsx",
        "disposition": "DEPRECATE",
        "refs": [r"fpa/HomeBlocks['\"]"],
        "own": ["frontend/components/fpa/HomeBlocks.tsx"],
        "to": "shared Home insights from registered widgets and Work",
        "gate": "cases, KPI values, scoped links kept",
    },
    {
        "id": "UX-07",
        "item": "frontend/components/fpa/Wizard.tsx",
        "disposition": "DEPRECATE",
        "refs": [r"fpa/Wizard['\"]"],
        "own": ["frontend/components/fpa/Wizard.tsx"],
        "to": "shared Project Space + Task Cockpit",
        "gate": "W01–W07 create/start proven (L-02)",
    },
    {
        "id": "UX-08",
        "item": "frontend/components/fpa/WorkspacePanel.tsx",
        "disposition": "DEPRECATE",
        "refs": [r"fpa/WorkspacePanel['\"]"],
        "own": ["frontend/components/fpa/WorkspacePanel.tsx"],
        "to": "shared Project Space",
        "gate": "artifact references and permissions kept (L-02, L-03)",
    },
    {
        "id": "UX-09",
        "item": "frontend/components/fpa/Workbench.tsx",
        "disposition": "DEPRECATE",
        "refs": [r"fpa/Workbench['\"]"],
        "own": ["frontend/components/fpa/Workbench.tsx"],
        "to": "widget placements in Project Space",
        "gate": "inline planning edits keep their audit (L-10)",
    },
    {
        "id": "UX-10",
        "item": "frontend/components/fpa/planning/ (Planning tabs)",
        "disposition": "DEPRECATE",
        "refs": [r"fpa/planning/"],
        "own": ["frontend/components/fpa/planning/"],
        "to": "frontend/components/widgets/ + inspectors",
        "gate": "every capability mapped (L-05)",
    },
    {
        "id": "UX-11",
        "item": "frontend/components/fpa/{BudgetControl,ActualsVariance,PeerBenchmarking,DashboardFrame}",
        "disposition": "DEPRECATE",
        "refs": [
            r"fpa/(BudgetControl|ActualsVariance|PeerBenchmarking|DashboardFrame)['\"]"
        ],
        "own": [
            "frontend/components/fpa/BudgetControl.tsx",
            "frontend/components/fpa/ActualsVariance.tsx",
            "frontend/components/fpa/PeerBenchmarking.tsx",
            "frontend/components/fpa/DashboardFrame.tsx",
        ],
        "to": "Widget Library",
        "gate": "every KPI/visual mapped or retired on purpose (L-05)",
    },
    {
        "id": "UX-12",
        "item": "frontend/app/admin/fpa/",
        "disposition": "DEPRECATE",
        "refs": [r"/admin/fpa"],
        "own": ["frontend/app/admin/fpa/"],
        "to": "Admin → Finance settings / Widget Registry / Agents & Policies",
        "gate": "settings and approvals unchanged",
    },
    {
        "id": "UX-13",
        "item": "frontend/components/fpa/{ui,types,format,embed}.tsx|ts + fpa.module.css (shared primitives)",
        "disposition": "EXTRACT before any deletion",
        "refs": [r"fpa/(ui|types|format|embed|fpa\.module\.css)['\"]"],
        "own": ["frontend/components/fpa/"],
        "to": "a neutral shared UI package (Dialog, formatting, styles)",
        "gate": "no non-FP&A file imports from components/fpa/ (L-04)",
    },
    {
        "id": "API-01",
        "item": "/api/fpa/* (frontend proxy + auto_ontology/server/fpa/router.py)",
        "disposition": "ADAPT (compatibility router)",
        "refs": [r"/api/fpa", r"fpa\.router|fpa import router|fpa_router"],
        "own": ["frontend/app/api/fpa/", "auto_ontology/server/fpa/router.py"],
        "to": "versioned finance domain APIs + compatibility router",
        "gate": "consumer graph + backward-compat tests",
    },
    {
        "id": "API-02",
        "item": "frontend/components/fpa/api.ts (client)",
        "disposition": "ADAPT",
        "refs": [r"fpa/api['\"]"],
        "own": ["frontend/components/fpa/api.ts"],
        "to": "generated client of the versioned APIs",
        "gate": "no consumer left on the old client",
    },
    {
        "id": "TILE-01",
        "item": "auto_ontology/server/fpa/tiles.py (provider tiles)",
        "disposition": "ADAPT",
        "refs": [r"fpa\.tiles|fpa import tiles|from \.tiles|\"budgeting_fpa\"\s*:"],
        "own": ["auto_ontology/server/fpa/tiles.py"],
        "to": "shared Widget Registry and placement registry (Step 02)",
        "gate": "registry returns equal governed results",
    },
    {
        "id": "MOD-01",
        "item": "module id budgeting_fpa",
        "disposition": "KEEP as adapter (R-06)",
        "refs": [r"budgeting_fpa"],
        "own": ["modules/budgeting_fpa/"],
        "to": "kept until every reference has a tested successor",
        "gate": "L-02, L-03, L-10",
    },
]

KEEP = [
    ("modules/budgeting_fpa/engine/", "finance engines"),
    ("modules/budgeting_fpa/data/contract.yaml", "data contract (19 entities)"),
    ("modules/budgeting_fpa/data/bindings/", "tenant bindings"),
    ("modules/budgeting_fpa/processes/", "W01–W07 process templates"),
    ("modules/budgeting_fpa/metrics.yaml", "registered FP&A metrics"),
    ("auto_ontology/server/fpa/data.py", "contract reader (compatibility adapter)"),
    ("auto_ontology/server/fpa/store.py", "fpa_* store"),
    ("auto_ontology/server/fpa/controls.py", "hard gate controls"),
    ("auto_ontology/server/work/", "Work runtime, gates, ledger"),
    ("auto_ontology/server/metrics/", "metric registry"),
    ("frontend/components/packs/DashboardGrid.tsx", "shared dashboard grid"),
    ("frontend/components/packs/CustomDashboard.tsx", "custom dashboards"),
    ("frontend/components/predict/ForecastWidget.tsx", "forecast widget"),
]

SCAN = [
    "frontend",
    "auto_ontology",
    "modules",
    "e2e",
    "mcp",
    "scripts",
    "skills",
    "helm",
    "deploy",
]
SKIP = re.compile(
    r"(^docs/|\.md$|\.lock$|package-lock\.json$|/__snapshots__/|\.svg$|\.png$|^scripts/step01/)"
)


def grep(pattern: str) -> list[str]:
    r = subprocess.run(
        ["git", "-C", str(ROOT), "grep", "-l", "-E", pattern, "--", *SCAN],
        text=True,
        capture_output=True,
        check=False,
    )
    return sorted(f for f in r.stdout.splitlines() if not SKIP.search(f))


def area(path: str) -> str:
    parts = path.split("/")
    if parts[0] in ("frontend", "auto_ontology", "modules") and len(parts) > 2:
        return (
            "/".join(parts[:3])
            if parts[1] in ("app", "components", "server", "harness")
            else "/".join(parts[:2])
        )
    return parts[0]


def manifest() -> dict[str, Any]:
    items = []
    for it in ITEMS:
        files = sorted({f for p in it["refs"] for f in grep(p)} - set())
        consumers = [f for f in files if not any(f.startswith(o) for o in it["own"])]
        exists = [o for o in it["own"] if (ROOT / o).exists()]
        items.append(
            {
                **{k: it[k] for k in ("id", "item", "disposition", "to", "gate")},
                "state": "ACTIVE_LEGACY",
                "exists": bool(exists),
                "consumers": consumers,
                "consumer_areas": dict(
                    Counter(area(f) for f in consumers).most_common()
                ),
            }
        )
    keep = [{"path": p, "what": w, "exists": (ROOT / p).exists()} for p, w in KEEP]
    templates = {}
    for y in sorted((ROOT / "modules/budgeting_fpa/processes").glob("W*.yaml")):
        m = re.search(r"^module_id:\s*(\S+)", y.read_text(), re.M)
        templates[y.name] = m.group(1) if m else None
    head = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True, capture_output=True
    ).stdout.strip()
    return {
        "git_commit": head,
        "items": items,
        "keep": keep,
        "process_templates_module_id": templates,
    }


def markdown(m: dict[str, Any]) -> str:
    out = [
        "| ID | Item | Disposition | Consumers (outside the item) | By area |",
        "|---|---|---|---|---|",
    ]
    for it in m["items"]:
        areas = ", ".join(f"`{a}` {n}" for a, n in it["consumer_areas"].items()) or "—"
        out.append(
            f"| {it['id']} | `{it['item']}` | {it['disposition']} | {len(it['consumers'])} | {areas} |"
        )
    return "\n".join(out)


def main() -> None:
    m = manifest()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(m, indent=1) + "\n")
    print(markdown(m))
    missing = [k["path"] for k in m["keep"] if not k["exists"]]
    if missing:
        print("KEEP paths missing:", missing, file=sys.stderr)


if __name__ == "__main__":
    main()
