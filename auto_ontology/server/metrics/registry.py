"""The metrics in force for one organisation: its modules' shipped definitions, overridden by approved versions.

Version 1 of every metric is the definition its module ships (``modules/<id>/metrics.yaml``), for the modules the
organisation uses and has bound its data to. A change is proposed and approved in Admin → Data → Metrics and stored
(``store``); the highest approved version is the one in force, a draft is never used, and earlier versions stay
readable in the history. When the store cannot be read (not migrated yet, or unreachable) the shipped definitions are
in force and the registry says so (``store_state``).
"""

from __future__ import annotations

import itertools
import logging
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from auto_ontology.server.metrics.definition import (
    DefinitionError,
    MetricDef,
    check,
    formula_metrics,
)

logger = logging.getLogger(__name__)

SEED_APPROVER = "module definition"
_SERIAL = itertools.count(1)
TTL_S = 60.0


@dataclass(frozen=True)
class Version:
    """One version of one metric for one organisation."""

    metric: MetricDef
    version: int
    status: str  # draft | approved | retired
    origin: str  # seed (shipped with the module) | store (proposed in Admin → Data → Metrics)
    owner: str | None = None
    proposed_by: str | None = None
    proposed_at: datetime | None = None
    reason: str | None = None
    approver: str | None = None
    approved_at: datetime | None = None
    effective_from: datetime | None = None
    retired_at: datetime | None = None

    def public(self) -> dict[str, Any]:
        iso = lambda d: d.isoformat() if d else None  # noqa: E731
        return {"version": self.version, "status": self.status, "origin": self.origin, "owner": self.owner,
                "proposed_by": self.proposed_by, "proposed_at": iso(self.proposed_at), "reason": self.reason,
                "approver": self.approver, "approved_at": iso(self.approved_at),
                "effective_from": iso(self.effective_from), "retired_at": iso(self.retired_at),
                "definition": self.metric.public()}  # fmt: skip


@dataclass
class OrgMetrics:
    tenant: Any
    modules: dict[
        str, Any
    ]  # module id -> modules._platform.contract.Module (the ones with a binding)
    versions: dict[str, list[Version]]  # metric id -> versions, oldest first
    seed_conflicts: list[dict[str, Any]] = field(default_factory=list)
    store_state: str = "ok"  # ok | not_migrated | unreachable
    serial: int = field(
        default_factory=lambda: next(_SERIAL)
    )  # changes with every build (a cache key for callers)

    @property
    def tenant_id(self) -> str:
        return self.tenant.tenant_id

    def current(self, metric_id: str) -> Version | None:
        """The version in force: the highest approved one (a draft is never used)."""
        approved = [
            v for v in self.versions.get(metric_id, []) if v.status == "approved"
        ]
        return approved[-1] if approved else None

    def metric(self, metric_id: str) -> MetricDef | None:
        v = self.current(metric_id)
        return v.metric if v else None

    def in_force(self) -> dict[str, Version]:
        return {k: v for k in self.versions if (v := self.current(k)) is not None}

    def binding_with(self, module_id: str) -> str:
        """The organisation's binding of a module (its CTEs), without the module's own period-dependent CTEs."""
        m = self.modules.get(module_id)
        b = (m.binding(self.tenant_id) or {}) if m else {}
        return str(b.get("with") or "").strip().rstrip(",")

    def contract(self, module_id: str) -> dict[str, Any]:
        """The module's contract as this organisation reads it: the parts its binding provides."""
        m = self.modules.get(module_id)
        return m.contract_for(self.tenant_id) if m else {}

    def physical(self, metric: MetricDef, column: str) -> tuple[str, str] | None:
        from auto_ontology.server.metrics import lineage  # noqa: PLC0415

        return lineage.source_column(
            self.binding_with(metric.module), metric.entity or "", column
        )

    def source_tables(
        self, metric: MetricDef, _seen: frozenset[str] = frozenset()
    ) -> list[str]:
        """The warehouse tables a metric reads (through its formula's metrics for a derived one)."""
        from auto_ontology.server.metrics import lineage  # noqa: PLC0415

        if metric.derived:
            out: list[str] = []
            for mid in formula_metrics(metric):
                part = self.metric(mid)
                if part is not None and mid not in _seen:
                    out += self.source_tables(part, _seen | {metric.id})
            return list(dict.fromkeys(out))
        w = self.binding_with(metric.module)
        tables = [lineage.source_table(w, metric.entity or "")]
        for d in metric.dimensions.values():
            if d.via:
                tables.append(lineage.source_table(w, d.via.entity))
        return [t for t in dict.fromkeys(tables) if t]


# --------------------------------------------------------------------------- the shipped definitions


def _modules_for(tenant: Any) -> dict[str, Any]:
    try:
        from modules._platform import registry as mreg  # noqa: PLC0415
    except ImportError:
        return {}
    order = list(getattr(tenant, "modules", ()) or ())
    mods = {
        m.id: m
        for m in mreg.modules().values()
        if m.id in order and m.binding(tenant.tenant_id)
    }
    return {k: mods[k] for k in order if k in mods}


def _seed_file(module: Any) -> Path:
    return Path(module.path) / "metrics.yaml"


def seed_definitions(module: Any, tenant_id: str | None = None) -> dict[str, MetricDef]:
    """A module's shipped definitions (``metrics.yaml``), each checked against the part of the module's contract it
    is written over (``part:``, default the main part). With *tenant_id*: only the metrics of the parts the
    organisation's binding provides, so an organisation never gets a metric over data it does not have."""
    p = _seed_file(module)
    if not p.exists():
        return {}
    raw = (yaml.safe_load(p.read_text()) or {}).get("metrics") or {}
    bound = set(module.parts_of(tenant_id)) if tenant_id else None
    out: dict[str, MetricDef] = {}
    parts: dict[str, str] = {}
    for mid, body in raw.items():
        body = dict(body)
        part = str(body.pop("part", None) or module.main_part)
        if bound is not None and part not in bound:
            continue
        out[mid] = MetricDef(id=mid, module=module.id, **body)
        parts[mid] = part
    for mid, m in out.items():
        check(m, {"entities": module.parts().get(parts[mid], {})}, set(out))
    return out


def _seed(
    tenant: Any, modules: dict[str, Any]
) -> tuple[dict[str, MetricDef], list[dict[str, Any]]]:
    """Every shipped definition of the organisation's modules. A metric two modules define differently is a conflict:
    the first module in the organisation's order wins, and the conflict is reported, never hidden."""
    out: dict[str, MetricDef] = {}
    conflicts: list[dict[str, Any]] = []
    for mid, module in modules.items():
        try:
            defs = seed_definitions(module, tenant.tenant_id)
        except (DefinitionError, ValueError) as e:
            conflicts.append(
                {
                    "metric": None,
                    "kind": "invalid_definition",
                    "severity": "conflict",
                    "source": f"modules/{mid}/metrics.yaml",
                    "says": str(e)[:300],
                }
            )
            continue
        for k, m in defs.items():
            if k not in out:
                out[k] = m
                continue
            same = {**out[k].public(), "module": None, "shown_on": None} == {
                **m.public(),
                "module": None,
                "shown_on": None,
            }
            if same:
                out[k] = replace(
                    out[k],
                    shown_on=tuple(dict.fromkeys((*out[k].shown_on, *m.shown_on))),
                )
            else:
                conflicts.append(
                    {
                        "metric": k,
                        "kind": "module_definitions",
                        "severity": "conflict",
                        "source": f"modules/{mid}/metrics.yaml",
                        "says": f"defined differently in {out[k].module} and {mid}",
                        "registry_says": f"the {out[k].module} module's definition is used",
                    }
                )
    # a formula may only use metrics the organisation has
    for k, m in list(out.items()):
        missing = [x for x in formula_metrics(m) if x not in out]
        if missing:
            conflicts.append(
                {
                    "metric": k,
                    "kind": "invalid_definition",
                    "severity": "conflict",
                    "source": f"modules/{m.module}/metrics.yaml",
                    "says": f"uses metrics this organisation does not have: {', '.join(missing)}",
                }
            )
            del out[k]
    return out, conflicts


# --------------------------------------------------------------------------- one organisation

_cache: dict[str, tuple[float, OrgMetrics]] = {}
_lock = threading.Lock()


def invalidate(tenant_id: str | None = None) -> None:
    with _lock:
        if tenant_id is None:
            _cache.clear()
        else:
            _cache.pop(tenant_id, None)


def build(
    tenant: Any,
    *,
    stored: list[dict[str, Any]] | None = None,
    store_state: str | None = None,
    owners: dict[str, str] | None = None,
) -> OrgMetrics:
    """The organisation's registry. ``stored``: its rows of the version store (read here when not given);
    ``owners``: metric id -> owner from the organisation's own glossary (the shipped version's owner)."""
    modules = _modules_for(tenant)
    seed, conflicts = _seed(tenant, modules)
    if stored is None:
        from auto_ontology.server.metrics import store  # noqa: PLC0415

        stored, store_state = store.read_versions(tenant.tenant_id)
    if owners is None:
        owners = _glossary_owners(tenant)
    versions: dict[str, list[Version]] = {}
    for k, m in seed.items():
        versions[k] = [
            Version(
                metric=m,
                version=1,
                status=m.status,
                origin="seed",
                owner=owners.get(k),
                approver=SEED_APPROVER if m.status == "approved" else None,
            )
        ]
    for row in sorted(stored or [], key=lambda r: (r["metric_id"], r["version"])):
        k = row["metric_id"]
        try:
            m = MetricDef(**{**row["definition"], "id": k, "status": row["status"]})
            if m.module in modules:
                check(m, modules[m.module].contract_for(tenant.tenant_id), set(seed) | set(versions))
        except (DefinitionError, ValueError) as e:
            conflicts.append(
                {
                    "metric": k,
                    "kind": "invalid_definition",
                    "severity": "conflict",
                    "source": f"stored version {row['version']}",
                    "says": str(e)[:300],
                }
            )
            continue
        v = Version(
            metric=m,
            version=int(row["version"]),
            status=row["status"],
            origin="store",
            owner=row.get("owner"),
            proposed_by=row.get("proposed_by"),
            proposed_at=row.get("proposed_at"),
            reason=row.get("reason"),
            approver=row.get("approver"),
            approved_at=row.get("approved_at"),
            effective_from=row.get("effective_from"),
            retired_at=row.get("retired_at"),
        )
        lst = versions.setdefault(k, [])
        lst[:] = [x for x in lst if x.version != v.version] + [v]
        lst.sort(key=lambda x: x.version)
    return OrgMetrics(
        tenant=tenant,
        modules=modules,
        versions=versions,
        seed_conflicts=conflicts,
        store_state=store_state or "ok",
    )


def for_tenant(tenant: Any) -> OrgMetrics:
    """The organisation's registry, cached for a minute (and dropped on every change made through the store)."""
    key = tenant.tenant_id
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < TTL_S and hit[1].tenant == tenant:
            return hit[1]
    org = build(tenant)
    with _lock:
        _cache[key] = (time.time(), org)
    return org


_tenants: dict[str, tuple[float, Any]] = {}


def tenant_by_id(tenant_id: str) -> Any | None:
    """The organisation by id: from the tenant store (cached for a minute), else the shipped seed (tests and offline
    use)."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    hit = _tenants.get(tenant_id)
    if hit and time.time() - hit[0] < TTL_S:
        return hit[1]
    t = None
    try:
        t = tenancy._load(tenant_id)  # noqa: SLF001 — the store's own reader
    except Exception:  # noqa: BLE001
        logger.debug("tenant store unreadable", exc_info=True)
    if t is None:
        t = next((x for x in tenancy.SEED if x.tenant_id == tenant_id), None)
    _tenants[tenant_id] = (time.time(), t)
    return t


def _glossary_owners(tenant: Any) -> dict[str, str]:
    """metric id -> owner, from the organisation's own metric glossary (when its pack has one)."""
    try:
        from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

        # the organisation's settings file only (its dashboards read the registry: building them here would loop)
        path = D.CONTENT / f"{tenant.tenant_id}.yaml"
        settings = yaml.safe_load(path.read_text()) if path.exists() else {}
        rows = D.glossary_rows(tenant, settings or {})
    except Exception:  # noqa: BLE001 — no glossary: the shipped versions have no named owner
        return {}
    return {
        str(r["metric_id"]): str(r["owner"])
        for r in rows
        if r.get("metric_id") and r.get("owner")
    }


# --------------------------------------------------------------------------- how a definition reads


def readable(org: OrgMetrics, m: MetricDef) -> str:
    """The definition in one line, naming the warehouse table it reads: what the chat and the dashboards say."""
    if m.derived:
        return str(m.formula)
    tables = org.source_tables(m)
    src = tables[0] if tables else m.entity
    text = f"{m.expression} from {src}"
    if m.where:
        text += f" where {m.where}"
    if m.time_column:
        text += f", {'last snapshot by' if m.time_basis == 'snapshot' else 'by'} {m.time_column}"
    if m.per_day:
        text += ", per day of the period"
    return text


def mentioned(org: OrgMetrics, question: str) -> list[MetricDef]:
    """The registered metrics in force whose name or a synonym the question uses (whole words, any case)."""
    import re  # noqa: PLC0415

    q = f" {re.sub(r'[^\w%&]+', ' ', (question or '').casefold())} "
    out = []
    for v in org.in_force().values():
        words = [v.metric.name, v.metric.id.replace("_", " "), *v.metric.synonyms]
        if any(f" {re.sub(r'[^\w%&]+', ' ', w.casefold()).strip()} " in q for w in words if w and w.strip()):
            out.append(v.metric)
    return out


def chat_rule(org: OrgMetrics, question: str) -> str:
    """The approved definitions of the metrics a chat question names, in the warehouse's own SQL (the chat writes SQL
    on the warehouse tables and never sees the module's binding). Empty when the question names none."""
    from auto_ontology.server.metrics import lineage  # noqa: PLC0415

    lines = []
    for m in mentioned(org, question):
        if m.derived:
            lines.append(f"- {m.name} = {m.formula} (each part as defined here)")
            continue
        sql = lineage.warehouse_sql(org.binding_with(m.module), m.entity or "", m.expression or "", m.where)
        if sql:
            lines.append(f"- {m.name}: {sql}")
    if not lines:
        return ""
    return (
        "Registered metric definitions of this organisation (approved; compute these figures exactly this way, "
        "signs and filters included, and add the period and the dimensions the question asks for):\n"
        + "\n".join(lines)
    )


def glossary_row(org: OrgMetrics, v: Version) -> dict[str, Any]:
    """A registered metric in the shape of the organisation's glossary rows (what tiles and insights already read)."""
    m = v.metric
    unit = (
        m.unit_label
        or m.currency
        or {"percent": "%", "count": "count"}.get(m.unit, m.unit)
    )
    notes = " ".join(x for x in (m.description, m.decided or "") if x)
    return {
        "metric_id": m.id,
        "metric_name": m.name,
        "version": v.version,
        "status": "registered",
        "owner": v.owner,
        "numerator": readable(org, m),
        "denominator": None,
        "unit": unit,
        "grain": m.grain,
        "notes": notes,
        "registry": True,
        "source_tables": org.source_tables(m),
        "synonyms": list(m.synonyms),
    }
