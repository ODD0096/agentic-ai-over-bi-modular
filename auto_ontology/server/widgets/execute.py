"""Status-aware, scoped evaluation of a widget (Step 02 §8.4) and its version-aware cache (§8.5).

Order, every evaluation: the reader may read the definition (module on, permissions, HR rule) → the configuration is
valid for that exact revision → the allowlisted provider runs in the reader's own scope (it re-checks access itself)
within the revision's time and row budget → actuals after the last closed month are never labelled ACTUAL → every
series carries its value class → a typed result with versions, evidence and a result hash.

The cache key holds the tenant, the reader's *entitlement* digest (permissions, roles, FP&A scope), the logical id,
revision and definition hash, the configuration digest and every source version the provider reports (cutoff, plan
versions, metric versions, forecast runs) and the validator version. An access check always runs before the cache is
read, so a cached result can never answer a request its reader may not make.
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timezone
from typing import Any

from auto_ontology.server import tenancy

from . import access, store, validators
from .providers import Ctx, Output, get
from .schemas import ControlStatus, SeriesClass, WidgetResult

log = logging.getLogger(__name__)

_cache: dict[str, tuple[float, str, dict[str, Any]]] = {}  # key -> (at, tenant, result)
_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="widget")
CACHE_MAX = 2000


def invalidate(tenant_id: str | None = None) -> None:
    """Drop cached results (a publish, retire or rollback of the organisation's widgets; Step 09 adds data events)."""
    with _lock:
        for k in [
            k for k, (_, t, _r) in _cache.items() if tenant_id is None or t == tenant_id
        ]:
            _cache.pop(k, None)
    try:
        from .providers import fpa_legacy  # noqa: PLC0415

        fpa_legacy.clear_memo()
    except Exception:  # noqa: BLE001
        pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _scope_public(tenant: tenancy.Tenant, uid: str) -> dict[str, Any]:
    if not tenant.has_module("budgeting_fpa"):
        return {}
    from auto_ontology.server.fpa import scope as sc  # noqa: PLC0415

    return sc.of(tenant.tenant_id, uid).public()


def cache_key(
    tenant: tenancy.Tenant,
    uid: str,
    lid: str,
    rev: dict[str, Any],
    cfg: dict[str, Any],
    versions: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """The §8.5 key and its readable parts (tests and the evidence show the parts, never the cached figures)."""
    parts = {
        "tenant": tenant.tenant_id,
        "entitlement": access.entitlement_digest(
            tenant.tenant_id, uid, _scope_public(tenant, uid)
        ),
        "widget": lid,
        "revision": rev["revision"],
        "definition_hash": rev["content_hash"],
        "config": store.sha256(cfg),
        "scope": {k: cfg.get(k, "all") for k in ("entity", "unit")},
        "period": cfg.get("period"),
        "comparison": cfg.get("view") or cfg.get("kpi"),
        "currency": tenant.reporting_currency,
        "versions": versions,
        "policy": validators.VALIDATOR_VERSION,
    }
    return store.sha256(parts), parts


def _result(
    tenant: tenancy.Tenant,
    lid: str,
    rev: dict[str, Any],
    cfg: dict[str, Any],
    out: Output,
    instance_id: str | None,
) -> WidgetResult:
    c = rev["content"]
    series = [
        SeriesClass(name=str(s["name"]), value_class=s.get("value_class"))
        for s in out.series
    ]
    payload = {
        "rows": out.rows,
        "render": out.render,
        "versions": out.data_product_versions,
        "metrics": out.metric_versions,
        "status": out.data_status,
    }
    return WidgetResult(
        tenant_id=tenant.tenant_id,
        instance_id=instance_id,
        logical_id=lid,
        resolved_definition_revision=rev["revision"],
        definition_hash=rev["content_hash"],
        resolved_scope=out.resolved_scope,
        config=cfg,
        as_of=out.as_of,
        actuals_cutoff=out.actuals_cutoff,
        currency=out.currency,
        amount_scale=c.get("currency_policy", {}).get("scale", "units"),
        time_basis=c.get("time_basis", "flow"),
        data_product_versions=out.data_product_versions,
        metric_versions=out.metric_versions,
        forecast_run_ref=out.forecast_run_ref,
        plan_artifact_ref=out.plan_artifact_ref,
        engine_version=out.engine_version,
        result_hash=store.sha256(payload),
        evidence_refs=out.evidence_refs,
        control_status=ControlStatus(state=out.control_state, findings=out.findings),
        data_status=out.data_status,
        value_class=out.value_class,
        series=series,
        rows=out.rows,
        render=out.render,
        title=out.title or c["display_name"],
        subtitle=out.subtitle,
        reason=out.reason,
        limitations=out.limitations,
        provenance_tier=out.provenance_tier,
        refreshed_at=_now(),
        lifecycle=rev["status"],
    )


def guard(out: Output, policy: list[str], max_rows: int) -> Output:
    """Hard rules on any provider's output: no ACTUAL after the last closed month (WL-T13), every series' value class
    inside the definition's status policy, the row budget; each breach is a finding, never a silent fix of a figure."""
    cut = out.actuals_cutoff
    if cut and out.rows:
        late = sorted(
            {
                str(r.get("x"))[:7]
                for r in out.rows
                if r.get("value_class") == "ACTUAL"
                and r.get("x")
                and str(r.get("x"))[:7] > cut
            }
        )
        if late:
            out.rows = [
                r
                for r in out.rows
                if not (
                    r.get("value_class") == "ACTUAL" and str(r.get("x") or "")[:7] > cut
                )
            ]
            out.findings.append(
                {
                    "code": "ACTUAL_AFTER_CUTOFF",
                    "periods": late,
                    "detail": f"rows labelled actual after the last closed month ({cut}) are not shown "
                    "as actuals",
                }
            )
    bad = sorted(
        {
            str(s.get("value_class"))
            for s in out.series
            if s.get("value_class") and s["value_class"] not in policy
        }
    )
    if bad:
        out.findings.append(
            {
                "code": "VALUE_CLASS_NOT_IN_POLICY",
                "classes": bad,
                "detail": "a series carries a value class the definition does not declare",
            }
        )
    if len(out.rows) > max_rows:
        out.limitations.append(
            f"Showing the first {max_rows} rows of {len(out.rows)} (the widget's row budget)."
        )
        out.rows = out.rows[:max_rows]
    if out.findings and out.data_status == "READY":
        out.data_status = "QUALIFIED"
    if out.findings and out.control_state in ("NOT_RUN", "PASS"):
        out.control_state = "WARN"
    return out


def evaluate(
    tenant: tenancy.Tenant,
    uid: str,
    lid: str,
    rev: dict[str, Any],
    config: dict[str, Any],
    *,
    instance_id: str | None = None,
    use_cache: bool = True,
) -> WidgetResult:
    """One result of one revision for one reader. ``validators.ConfigError`` for a configuration the revision does
    not allow; every other failure is a typed result (ACCESS_DENIED, NOT_READY, ERROR …), never an exception."""
    c = rev["content"]
    cfg = validators.check_config(c, config)
    if not access.can_read(c, tenant.tenant_id, uid):
        return _result(
            tenant,
            lid,
            rev,
            cfg,
            Output(
                data_status="ACCESS_DENIED",
                reason="You do not have access to this widget's data.",
            ),
            instance_id,
        )
    prov = get(c["provider"]["ref"])
    if prov is None or prov.kind != c["provider"]["kind"]:
        return _result(
            tenant,
            lid,
            rev,
            cfg,
            Output(data_status="ERROR", reason="Its provider is not allowlisted."),
            instance_id,
        )
    ctx = Ctx(
        tenant=tenant,
        user_id=uid,
        logical_id=lid,
        revision=rev["revision"],
        definition=c,
        config=cfg,
    )
    try:
        versions = prov.versions(ctx)
    except Exception as exc:  # noqa: BLE001 — unknown versions are part of the key, never assumed current
        versions = {"unavailable": type(exc).__name__}
    key, _ = cache_key(tenant, uid, lid, rev, cfg, versions)
    ttl = int((c.get("cache_policy") or {}).get("ttl_s", 120))
    if use_cache and ttl:
        with _lock:
            hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return WidgetResult.model_validate(
                {**hit[2], "served_from_cache": True, "instance_id": instance_id}
            )
    budget = int(c.get("max_runtime_ms", 20000)) / 1000.0
    fut = _pool.submit(prov.run, ctx)
    try:
        out = fut.result(timeout=budget)
    except FutureTimeout:
        fut.cancel()
        out = Output(
            data_status="ERROR",
            reason=f"The figures took longer than this widget's budget "
            f"({int(budget * 1000)} ms). Try again later.",
        )
    except validators.ConfigError:
        raise
    except Exception as exc:  # noqa: BLE001 — one widget failing is a typed error, never a blank success
        log.warning(
            "widget %s r%s failed for %s",
            lid,
            rev["revision"],
            tenant.tenant_id,
            exc_info=True,
        )
        out = Output(
            data_status="ERROR",
            reason=f"The figures could not be computed ({type(exc).__name__}).",
        )
    out = guard(
        out,
        list((c.get("status_policy") or {}).get("value_classes") or []),
        int(c.get("max_rows", 500)),
    )
    res = _result(tenant, lid, rev, cfg, out, instance_id)
    if use_cache and ttl and res.data_status not in ("ERROR", "ACCESS_DENIED"):
        with _lock:
            if len(_cache) > CACHE_MAX:
                _cache.clear()
            _cache[key] = (time.time(), tenant.tenant_id, res.model_dump(mode="json"))
    return res
