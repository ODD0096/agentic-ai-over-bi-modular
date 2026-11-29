"""The module contract: what a module folder holds and how it is read.

A module folder (modules/<id>/) has:
  module.yaml            id, title, the product features it implements, business functions, description, settings, filters, periods
  data/contract.yaml     the logical model the module reads (entities, columns, meaning)
  data/erd.mmd           the logical ERD (Mermaid)
  data/bindings/<tenant>.yaml   per organisation: how its own tables map onto the contract (SQL CTEs)
  dashboards/*.yaml      dashboards whose tiles read the CONTRACT, never a client's tables
  agents/*.yaml          agents: role, provider + model, prompts and skills they use, tools (read / propose only)
  prompts/*.md           every prompt as a file
  skills/*.md            house-style skills
  evals/cases.yaml       eval cases; evals/rubric.yaml the judge's criteria
  tests/                 the module's unit tests
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


class ContractError(ValueError):
    """A module folder that does not follow the contract."""


# Parsed files, kept until the file changes (its mtime and size): the dashboards route read every module's YAML on
# each request, a quarter of a second each time. A copy is handed out, so a caller that edits what it got changes
# nothing for the next one.
_parsed: dict[Path, tuple[tuple[int, int], Any]] = {}
_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _yaml(p: Path) -> Any:
    try:
        st = p.stat()
    except FileNotFoundError:
        return None
    stamp = (st.st_mtime_ns, st.st_size)
    hit = _parsed.get(p)
    if hit is None or hit[0] != stamp:
        hit = (stamp, yaml.load(p.read_text(), Loader=_Loader))  # noqa: S506 — a safe loader
        _parsed[p] = hit
    return copy.deepcopy(hit[1])


@dataclass
class Module:
    id: str
    path: Path
    manifest: dict[str, Any]
    contract: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ manifest
    @property
    def title(self) -> str:
        return self.manifest["title"]

    @property
    def functions(self) -> list[str]:
        return list(self.manifest.get("functions") or [])

    def summary(self) -> dict[str, Any]:
        """What the admin and the engine show about the module."""
        m = self.manifest
        return {"id": self.id, "title": m["title"], "functions": self.functions, "description": m.get("description", ""),
                "implements": m.get("implements", []), "settings": m.get("settings", {}), "bindings": self.bindings(),
                **({"status": m["status"]} if m.get("status") else {}),
                # the product module it is part of on Admin → Modules and in the Agent Store (owner, 20 Nov 2026)
                **({"store_module": m["store_module"]} if m.get("store_module") else {})}

    # ------------------------------------------------------------------ data
    def bindings(self) -> list[str]:
        d = self.path / "data" / "bindings"
        return sorted(p.stem for p in d.glob("*.yaml")) if d.exists() else []

    def binding(self, tenant_id: str) -> dict[str, Any] | None:
        b = _yaml(self.path / "data" / "bindings" / f"{tenant_id}.yaml")
        if b is not None and b.get("tenant_id") != tenant_id:
            raise ContractError(f"{self.id}: binding {tenant_id}.yaml names another organisation")
        return b

    # ------------------------------------------------------------------ contract parts
    # A module's data contract may come in parts (owner, 20 Nov 2026: Budgeting & FP&A is one package for both an
    # organisation with a general ledger and balance sheet and one with the FP&A cockpit's warehouse): the main part is
    # data/contract.yaml (named by `contract_part` in module.yaml, default "main"), every other part is
    # data/contract.<part>.yaml. An organisation's binding names the parts it provides (`parts: [...]`, default the
    # main part) and provides every entity of those parts; an entity name is unique within a part, and the parts one
    # binding names may not share an entity name.
    @property
    def main_part(self) -> str:
        return str(self.manifest.get("contract_part") or "main")

    def parts(self) -> dict[str, dict[str, Any]]:
        """Every part of the module's contract, by name: its entities."""
        return dict(self.contract.get("parts") or {})

    def parts_of(self, tenant_id: str) -> list[str]:
        """The parts the organisation's binding provides; [] without a binding."""
        b = self.binding(tenant_id)
        if not b:
            return []
        named = [str(x) for x in (b.get("parts") or [self.main_part])]
        unknown = [x for x in named if x not in self.parts()]
        if unknown:
            raise ContractError(f"{self.id}: binding {tenant_id}.yaml names unknown contract parts {unknown}")
        return named

    def binds(self, tenant_id: str, part: str) -> bool:
        """Whether the organisation's binding provides this part of the contract."""
        try:
            return part in self.parts_of(tenant_id)
        except ContractError:
            return False

    def contract_for(self, tenant_id: str) -> dict[str, Any]:
        """The contract as one organisation reads it: the entities of the parts its binding provides."""
        entities: dict[str, Any] = {}
        for part in self.parts_of(tenant_id):
            entities.update(self.parts()[part])
        return {**{k: v for k, v in self.contract.items() if k not in ("entities", "parts")}, "entities": entities}

    def shared_sql(self, tenant_id: str) -> str:
        """The organisation's binding and the module's shared CTEs, joined: what every query of the module reads (the
        shared CTEs of the module and of the contract parts the organisation provides)."""
        b = self.binding(tenant_id) or {}
        parts = self.manifest.get("parts") or {}
        own = [self.manifest.get("with", "")] + [(parts.get(p) or {}).get("with", "") for p in self.parts_of(tenant_id)]
        return ",\n".join(x.strip().rstrip(",") for x in (b.get("with", ""), *own) if x and x.strip())

    def erd(self) -> str:
        p = self.path / "data" / "erd.mmd"
        return p.read_text() if p.exists() else ""

    # ------------------------------------------------------------------ content
    def dashboards(self) -> list[dict[str, Any]]:
        """The module's dashboards, in the order module.yaml lists them (`dashboards: [id, …]`), the rest after."""
        out = []
        for p in sorted((self.path / "dashboards").glob("*.yaml")):
            d = _yaml(p) or {}
            d.setdefault("module", self.id)
            out.append(d)
        order = [str(x) for x in (self.manifest.get("dashboards") or [])]
        return sorted(out, key=lambda d: order.index(d.get("id")) if d.get("id") in order else len(order))

    def prompt(self, name: str) -> str:
        p = self.path / "prompts" / f"{name}.md"
        if not p.exists():
            raise ContractError(f"{self.id}: no prompt {name}.md")
        return p.read_text()

    def skill(self, name: str) -> str:
        return (self.path / "skills" / f"{name}.md").read_text()

    def agents(self) -> dict[str, dict[str, Any]]:
        # each agent carries its registry id (<module>.<name>) so its runs are recorded as its own (agents_registry)
        return {p.stem: {**(_yaml(p) or {}), "_id": f"{self.id}.{p.stem}"}
                for p in sorted((self.path / "agents").glob("*.yaml"))}

    def processes(self) -> dict[str, dict[str, Any]]:
        """The module's Work process templates (``processes/*.yaml``), by file name. The Work platform validates their
        graph, roles and checks (auto_ontology/server/work/templates.py); an organisation adopts one as a draft."""
        return {p.name: (_yaml(p) or {}) for p in sorted((self.path / "processes").glob("*.yaml"))}

    def eval_cases(self) -> list[dict[str, Any]]:
        return (_yaml(self.path / "evals" / "cases.yaml") or {}).get("cases", [])

    def rubric(self) -> dict[str, Any]:
        return _yaml(self.path / "evals" / "rubric.yaml") or {}


REQUIRED = ("id", "title", "functions", "description")


def load(path: Path) -> Module:
    """Read and check one module folder."""
    m = _yaml(path / "module.yaml")
    if not isinstance(m, dict):
        raise ContractError(f"{path.name}: module.yaml is missing")
    missing = [k for k in REQUIRED if not m.get(k)]
    if missing:
        raise ContractError(f"{path.name}: module.yaml lacks {', '.join(missing)}")
    if m["id"] != path.name:
        raise ContractError(f"{path.name}: module.yaml id {m['id']!r} differs from the folder name")
    mod = Module(id=m["id"], path=path, manifest=m, contract=_contract(path, m))
    validate(mod)
    return mod


def _contract(path: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """data/contract.yaml (the main part) and data/contract.<part>.yaml (the other parts). ``entities`` stays the main
    part's, as before; ``parts`` holds every part's entities."""
    main = _yaml(path / "data" / "contract.yaml") or {}
    parts = {str(manifest.get("contract_part") or "main"): dict(main.get("entities") or {})}
    for p in sorted((path / "data").glob("contract.*.yaml")) if (path / "data").exists() else []:
        part = p.name[len("contract."):-len(".yaml")]
        parts[part] = dict((_yaml(p) or {}).get("entities") or {})
    return {**main, "parts": parts} if main or len(parts) > 1 else {}


def validate(mod: Module) -> None:
    """The checks every module passes (also run by its tests): a contract for any binding, every agent's prompts
    and skills exist, agents only read or propose."""
    if mod.bindings() and not any(mod.parts().values()):
        raise ContractError(f"{mod.id}: bindings without data/contract.yaml entities")
    for tenant in mod.bindings():
        named = mod.parts_of(tenant)
        # an entity two parts define is allowed only when the binding names it as shared: it then provides both parts'
        # columns on its rows (checked by executing the binding: modules/budgeting_fpa/tests/test_data_contract.py)
        shared = set((mod.binding(tenant) or {}).get("shared_entities") or [])
        seen: dict[str, str] = {}
        for part in named:
            for ent in mod.parts()[part]:
                if ent in seen and ent not in shared:
                    raise ContractError(f"{mod.id}: binding {tenant}.yaml names parts {seen[ent]} and {part}, "
                                        f"which both define {ent}")
                seen[ent] = part
    for name, a in mod.agents().items():
        for p in a.get("prompts", []):
            if not (mod.path / "prompts" / f"{p}.md").exists():
                raise ContractError(f"{mod.id}: agent {name} uses missing prompt {p}.md")
        for s in a.get("skills", []):
            if not (mod.path / "skills" / f"{s}.md").exists():
                raise ContractError(f"{mod.id}: agent {name} uses missing skill {s}.md")
        bad = [t for t in a.get("tools", []) if t.get("authority") not in ("read", "propose")]
        if bad:
            raise ContractError(f"{mod.id}: agent {name} has tools that are not read or propose: {bad}")
        if a.get("provider") not in (None, "openai", "anthropic"):
            raise ContractError(f"{mod.id}: agent {name} names an unknown provider {a.get('provider')!r}")
    for fname, proc in mod.processes().items():
        if proc.get("module_id", mod.id) != mod.id:
            raise ContractError(f"{mod.id}: process {fname} names another module")
        holders = [proc.get("instance_setup") or {}] + [s for s in proc.get("steps") or [] if isinstance(s, dict)]
        for h in holders:
            f = h.get("form")
            if isinstance(f, str) and not (mod.path / f).exists():
                raise ContractError(f"{mod.id}: process {fname} uses missing form {f}")
            for key in ("agent",):
                if h.get(key) and h[key] not in mod.agents():
                    raise ContractError(f"{mod.id}: process {fname} uses missing agent {h[key]}")
            prep = h.get("preparation") or {}
            if prep.get("agent") and prep["agent"] not in mod.agents():
                raise ContractError(f"{mod.id}: process {fname} uses missing agent {prep['agent']}")
