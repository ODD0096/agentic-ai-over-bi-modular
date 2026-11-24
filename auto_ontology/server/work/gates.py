"""Registered validators and gate predicates (spec §7.1, §9.12; ADR-WORK-004).

A template names a check by its registered name with typed parameters; it never carries code. Each check is
deterministic, returns a pass or fail with a reason code, and leaves an ``evidence_validation_receipt`` (input and
output hashed), so a gate decision can be shown and reproduced. The same registry serves ``SYSTEM_VALIDATE`` steps
and the ``gates`` of a human step; a gate that fails blocks the transition whatever an AI option recommends (§7.3).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Callable

from auto_ontology.server import tenancy

from . import store

logger = logging.getLogger(__name__)
RULE_VERSION = "work-gates-1"


@dataclass
class Result:
    ok: bool
    code: str
    detail: str
    unavailable: bool = False  # a source could not be read: the gate fails closed (§9.13)


@dataclass
class Check:
    name: str
    label: str
    params: dict[str, type]  # parameter name → type
    run: Callable[["Ctx", dict[str, Any]], Result]
    hard: bool = False  # a hard control: a failure can never be overridden, not even by a module super-approver
    module: str | None = None  # the module that registered it (None: the platform's own)


@dataclass
class Ctx:
    tenant_id: str
    process: dict[str, Any] | None
    item: dict[str, Any] | None = None
    candidate: dict[str, Any] | None = None  # the frozen version a gate decided on (post-gate review)
    decision: dict[str, Any] | None = None  # the human decision a post-gate review checks


# ----------------------------------------------------------------------------------------------- the checks


def _data_fresh(ctx: Ctx, p: dict[str, Any]) -> Result:
    """The organisation's data reaches a date within ``max_age_days`` of today (the dashboards' as-of)."""
    max_age = int(p.get("max_age_days", 45))
    tenant = tenancy._load(ctx.tenant_id)
    if tenant is None:
        return Result(False, "no_tenant", "The organisation could not be read.", unavailable=True)
    try:
        from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

        asof = D._asof(tenant, D.pack_for(tenant))
    except Exception as exc:  # noqa: BLE001
        logger.info("data_fresh: as-of unreadable for %s: %s", ctx.tenant_id, exc)
        return Result(False, "source_unavailable", "The data's as-of date could not be read.", unavailable=True)
    if not asof:
        return Result(False, "no_asof", "The data has no as-of date.")
    d = asof if isinstance(asof, date) else date.fromisoformat(str(asof)[:10])
    age = (datetime.now(timezone.utc).date() - d).days
    if age > max_age:
        return Result(False, "stale_data", f"The data reaches {d.isoformat()}, {age} days ago (the limit is {max_age}).")
    return Result(True, "fresh", f"The data reaches {d.isoformat()} ({age} days ago, within {max_age}).")


def _setup_complete(ctx: Ctx, p: dict[str, Any]) -> Result:
    fields = [str(f) for f in p.get("fields") or []]
    setup = (ctx.process or {}).get("setup") or {}
    missing = [f for f in fields if setup.get(f) in (None, "", [])]
    if missing:
        return Result(False, "setup_incomplete", f"The process setup lacks: {', '.join(missing)}.")
    return Result(True, "setup_complete", "Every required setup field is filled in.")


def _field_within(ctx: Ctx, p: dict[str, Any]) -> Result:
    """A numeric field of the setup is at most ``max`` (e.g. an amount within an authority threshold)."""
    field, limit = str(p.get("field") or ""), p.get("max")
    v = ((ctx.process or {}).get("setup") or {}).get(field)
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return Result(False, "field_missing", f"{field} is not a number in the setup.")
    if limit is not None and v > float(limit):
        return Result(False, "over_threshold", f"{field} is {v:g}, above the threshold of {float(limit):g}.")
    return Result(True, "within_threshold", f"{field} is {v:g}, within the threshold of {float(limit):g}.")


def _package(ctx: Ctx) -> dict[str, Any] | None:
    if not ctx.item:
        return None
    return store.q("SELECT * FROM decision_package WHERE tenant_id=%s AND work_item_id=%s AND superseded_at IS NULL "
                   "ORDER BY created_at DESC LIMIT 1", (ctx.tenant_id, ctx.item["id"]), one=True)


def _evidence_complete(ctx: Ctx, p: dict[str, Any]) -> Result:
    """The item's current decision package has at least ``min_verified`` verified facts and no unsupported one."""
    pkg = _package(ctx)
    if not pkg:
        return Result(False, "no_package", "No prepared decision package: ask the agent to prepare, or request evidence.")
    claims = store.q("SELECT verification_state FROM evidence_claim WHERE tenant_id=%s AND package_id=%s",
                     (ctx.tenant_id, pkg["id"]))
    verified = sum(1 for c in claims if c["verification_state"] == "VERIFIED")
    bad = [c for c in claims if c["verification_state"] in ("MISSING", "UNSUPPORTED")]
    need = int(p.get("min_verified", 1))
    if verified < need:
        return Result(False, "too_few_verified", f"{verified} verified fact(s); this gate needs {need}.")
    if bad and not p.get("allow_unsupported"):
        return Result(False, "unsupported_claims", f"{len(bad)} fact(s) in the package are not supported by evidence.")
    return Result(True, "evidence_complete", f"{verified} verified fact(s), none unsupported.")


def _no_contradiction(ctx: Ctx, p: dict[str, Any]) -> Result:
    pkg = _package(ctx)
    n = 0
    if pkg:
        n = len(store.q("SELECT 1 FROM evidence_claim WHERE tenant_id=%s AND package_id=%s AND verification_state='CONTRADICTED'",
                        (ctx.tenant_id, pkg["id"])))
    if ctx.item:
        n += len(store.q("SELECT 1 FROM evidence_reference WHERE tenant_id=%s AND subject_type='work_item' AND subject_id=%s "
                         "AND verification_state='CONTRADICTED'", (ctx.tenant_id, ctx.item["id"])))
    if n:
        return Result(False, "contradicted", f"{n} piece(s) of evidence contradict each other: escalate or clarify first.")
    return Result(True, "no_contradiction", "No contradicting evidence.")


def _required_documents(ctx: Ctx, p: dict[str, Any]) -> Result:
    """Linked document versions exist for each required relation (e.g. a policy), and each is still the current,
    active version of its document (an outdated or withdrawn version does not authorise a gate, AC-36)."""
    from . import documents  # noqa: PLC0415

    rels = [str(r) for r in p.get("relations") or ["policy"]]
    subjects = [("process", ctx.process["id"])] if ctx.process else []
    if ctx.item:
        subjects.append(("work_item", ctx.item["id"]))
    missing, stale = [], []
    for rel in rels:
        links = []
        for st, sid in subjects:
            links += store.q("SELECT * FROM context_link WHERE tenant_id=%s AND subject_type=%s AND subject_id=%s "
                             "AND relation_type=%s AND object_type='document' AND relevance='relevant' AND valid_to IS NULL",
                             (ctx.tenant_id, st, sid, rel))
        if not links:
            missing.append(rel)
            continue
        current = [lk for lk in links if documents.version_state(ctx.tenant_id, lk["object_ref"], lk["object_version"]) == "current"]
        if not current:
            stale.append(rel)
    if missing:
        return Result(False, "documents_missing", f"No linked document for: {', '.join(missing)}.")
    if stale:
        return Result(False, "documents_outdated", f"The linked {', '.join(stale)} is outdated or withdrawn: link the current version.")
    return Result(True, "documents_present", f"A current document is linked for: {', '.join(rels)}.")


REGISTRY: dict[str, Check] = {c.name: c for c in (
    Check("data_fresh", "The data is recent", {"max_age_days": int}, _data_fresh),
    Check("setup_complete", "The setup is complete", {"fields": list}, _setup_complete),
    Check("field_within", "A setup amount is within a threshold", {"field": str, "max": float}, _field_within),
    Check("evidence_complete", "The decision's evidence is complete", {"min_verified": int, "allow_unsupported": bool},
          _evidence_complete),
    Check("no_contradicted_evidence", "No contradicting evidence", {}, _no_contradiction),
    Check("required_documents", "Required documents are linked and current", {"relations": list}, _required_documents),
)}


# Modules add their own deterministic checks by registering them here when imported (e.g. the FP&A controls:
# balance sheet ties, published hash equals approved hash). Loaded on first use, so the platform starts without them.
PROVIDERS = ("auto_ontology.server.fpa.controls", "auto_ontology.server.targets.checks", "auto_ontology.server.budget.checks")
_providers_loaded = False
_providers_lock = threading.RLock()


def register(check: Check) -> None:
    if check.name in REGISTRY and REGISTRY[check.name] is not check and REGISTRY[check.name].module != check.module:
        raise ValueError(f"Two modules register the check {check.name}")
    REGISTRY[check.name] = check


def load_providers() -> None:
    global _providers_loaded
    if _providers_loaded:
        return
    # concurrent first requests: the flag is set only once every provider is imported, under a lock, so no request
    # reads the registry while another thread is still filling it
    with _providers_lock:
        if _providers_loaded:
            return
        import importlib  # noqa: PLC0415

        for mod in PROVIDERS:
            try:
                importlib.import_module(mod)
            except Exception as exc:  # noqa: BLE001 — a module's checks missing: its templates fail validation, loudly
                logger.warning("Check provider %s not loaded: %s", mod, exc)
        _providers_loaded = True


def check_spec(spec: Any, where: str) -> list[str]:
    """Problems with a check named in a template: unknown name, unknown parameter, wrong type."""
    load_providers()
    if isinstance(spec, str):
        spec = {"name": spec}
    if not isinstance(spec, dict) or "name" not in spec:
        return [f"{where}: a check is {{name, params}}"]
    c = REGISTRY.get(spec["name"])
    if not c:
        return [f"{where}: '{spec['name']}' is not a registered check ({', '.join(sorted(REGISTRY))})"]
    errs = []
    for k, v in (spec.get("params") or {}).items():
        if k not in c.params:
            errs.append(f"{where}: {spec['name']} has no parameter '{k}'")
        elif c.params[k] is float and not isinstance(v, (int, float)) or c.params[k] is not float and not isinstance(v, c.params[k]):
            errs.append(f"{where}: {spec['name']}.{k} must be {c.params[k].__name__}")
    return errs


def run(cur: Any, ctx: Ctx, spec: Any, subject_type: str, subject_id: str) -> dict[str, Any]:
    """Run one check and record its receipt in the caller's transaction."""
    load_providers()
    spec = {"name": spec} if isinstance(spec, str) else spec
    c = REGISTRY[spec["name"]]
    params = spec.get("params") or {}
    try:
        res = c.run(ctx, params)
    except Exception as exc:  # noqa: BLE001 — a failing check fails closed
        logger.warning("Check %s failed to run: %s", c.name, exc)
        res = Result(False, "check_error", "The check could not run.", unavailable=True)
    inp = store.sha256({"check": c.name, "params": params, "subject": subject_id})
    out = store.sha256({"ok": res.ok, "code": res.code, "detail": res.detail})
    rc = store.row(cur.execute(
        """INSERT INTO evidence_validation_receipt (tenant_id, subject_type, subject_id, validator_type, rule_version,
               status, reason_code, detail, input_hash, output_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (ctx.tenant_id, subject_type, subject_id, c.name, RULE_VERSION,
         "PASS" if res.ok else ("UNAVAILABLE" if res.unavailable else "FAIL"), res.code, res.detail, inp, out)).fetchone())
    return {"name": c.name, "label": c.label, "ok": res.ok, "code": res.code, "detail": res.detail,
            "unavailable": res.unavailable, "receipt_id": rc["id"], "hard": c.hard}


def preview(ctx: Ctx, spec: Any) -> dict[str, Any]:
    """Run a check without a receipt (to show a gate's state before anyone acts)."""
    load_providers()
    spec = {"name": spec} if isinstance(spec, str) else spec
    c = REGISTRY[spec["name"]]
    try:
        res = c.run(ctx, spec.get("params") or {})
    except Exception:  # noqa: BLE001
        res = Result(False, "check_error", "The check could not run.", unavailable=True)
    return {"name": c.name, "label": c.label, "ok": res.ok, "code": res.code, "detail": res.detail,
            "unavailable": res.unavailable}


def catalog() -> list[dict[str, Any]]:
    load_providers()
    return [{"name": c.name, "label": c.label, "params": {k: t.__name__ for k, t in c.params.items()},
             "hard": c.hard, "module": c.module} for c in REGISTRY.values()]
