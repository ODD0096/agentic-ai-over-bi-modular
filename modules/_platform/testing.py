"""Checks every module passes, for its own tests (no database needed):

- it loads and validates (contract, agents, prompts, skills);
- every table a tile, badge or evidence query reads is a contract entity, a CTE of that query or a shared CTE of the
  module — never an organisation's own table (no schema-qualified names);
- every binding provides every entity with every contract column;
- its agents only read or propose, its evals have figure and analysis cases and a judge's rubric.
"""

from __future__ import annotations

import re
from typing import Any

from . import registry
from .contract import Module, validate

_READS = re.compile(r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_.]*)", re.I)
_CTE = re.compile(r"(?:^|,|\bWITH)\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s+(?:NOT\s+MATERIALIZED\s+|MATERIALIZED\s+)?\(", re.I)
_KEYWORDS = {"lateral", "unnest", "generate_series", "values"}


def _queries(mod: Module) -> list[tuple[str, str]]:
    out = []
    for d in mod.dashboards():
        for t in d.get("tiles", []):
            out.append((f"{d['id']}/{t['id']}", t["sql"]))
            out += [(f"{d['id']}/{t['id']}/evidence", e["sql"]) for e in t.get("evidence", [])]
        out += [(f"{d['id']}/badge {b.get('label')}", b["sql"]) for b in d.get("badges", [])]
    if mod.manifest.get("asof_sql"):
        out.append(("asof_sql", mod.manifest["asof_sql"]))
    return out


def unknown_reads(mod: Module) -> list[str]:
    """Tables a query reads that are neither contract entities nor CTEs (an empty list is what a module must give)."""
    entities = set((mod.contract.get("entities") or {}).keys())
    shared = set(_CTE.findall(mod.manifest.get("with", "") or ""))
    bad = []
    for where, sql in _queries(mod):
        local = set(_CTE.findall(sql))
        for name in _READS.findall(sql):
            if "." in name:
                bad.append(f"{where}: reads {name} (an organisation's own table)")
            elif name.lower() not in _KEYWORDS and name not in entities | shared | local:
                bad.append(f"{where}: reads {name}, which is not in the contract")
    return bad


def unbound(mod: Module) -> list[str]:
    """Contract columns a binding does not provide (an empty list is what every binding must give)."""
    missing = []
    for tenant in mod.bindings():
        body = (mod.binding(tenant) or {}).get("with", "")
        for ent, spec in (mod.contract.get("entities") or {}).items():
            m = re.search(rf"\b{ent}\s+AS\s+(?:NOT\s+MATERIALIZED\s+)?\((.*?)\)\s*(?:,|$)", body, re.S | re.I)
            if not m:
                missing.append(f"{tenant}: no {ent}")
                continue
            missing += [f"{tenant}: {ent}.{c}" for c in spec.get("columns", {}) if not re.search(rf"\b{c}\b", m.group(1))]
    return missing


def check_module(mod_id: str) -> Module:
    mod = registry.get(mod_id)
    assert mod is not None, f"no module {mod_id}"
    validate(mod)
    assert not unknown_reads(mod), "\n".join(unknown_reads(mod))
    assert mod.bindings(), f"{mod_id} has no binding"
    assert not unbound(mod), "\n".join(unbound(mod))
    agents: dict[str, Any] = mod.agents()
    assert all(t["authority"] in ("read", "propose") for a in agents.values() for t in a.get("tools", []))
    kinds = {c["kind"] for c in mod.eval_cases()}
    assert kinds == {"figure", "analysis"}, kinds
    assert mod.rubric()["pass_mean"] >= 4.0
    return mod
