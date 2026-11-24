"""Validation of widget definitions and instance configurations (Step 02 §7 Validation Report, §8.4 step 3).

Server-side and mandatory: a draft — written by a person or proposed by an agent — is checked before it can be
validated, and a configuration is checked against the exact revision's ``filter_schema`` before any provider runs.
A finding is a reason in words, never a silent fix.
"""

from __future__ import annotations

import re
from typing import Any

from .providers import ALLOWED

VALIDATOR_VERSION = "widget-validator-1"


class ConfigError(ValueError):
    """An instance configuration the revision does not allow (HTTP 422)."""


# what each provider can draw, and the filter values it serves
RENDERERS: dict[str, set[str]] = {
    "fpa.kpi": {"kpi"},
    "fpa.trend": {"line", "forecast"},
    "fpa.variance": {"waterfall", "table"},
    "fpa.contribution": {"columns", "bar", "table"},
    "fpa.scenarios": {"bar", "comparison", "table"},
    "forecast.official": {"forecast", "line"},
    "predict.approved": {"forecast"},
    "evidence.metrics": {"evidence", "table"},
    "analysis.diagnostics": {"insight"},
    "simulation.drivers": {"table"},
    "simulation.compare": {"bar", "comparison", "table"},
    "simulation.sensitivity": {"bar", "table"},
    "optimization.tradeoffs": {"table", "comparison"},
    "optimization.headroom": {"bar", "table"},
    "optimization.mix": {"bar", "table"},
    "optimization.impact": {"table"},
    "optimization.evidence": {"evidence", "table"},
    "optimization.advisor": {"insight", "table"},
    "baseline.kpis": {"kpi"},
    "baseline.controls": {"table", "evidence"},
    "baseline.diagnostics": {"table", "insight"},
    "targets.comparison": {"bar", "table"},
    "targets.allocation": {"bar", "table"},
    "budget.gap": {"bar", "table"},
    "budget.vs_target": {"bar", "table"},
    "budget.phasing": {"bar", "table"},
    "budget.validation": {"table", "evidence"},
    "contract.only": {
        "kpi",
        "line",
        "bar",
        "columns",
        "donut",
        "waterfall",
        "table",
        "insight",
        "comparison",
        "evidence",
        "stacked",
        "heatmap",
        "forecast",
    },
}
FINANCE_PROVIDERS = (
    "fpa.",
    "forecast.",
    "evidence.",
    "analysis.",
    "simulation.",
    "optimization.",
)
HR_MARKERS = ("position", "salary", "salaries", "hr.", "payroll_detail")
_CODE = [
    re.compile(r"(?is)\bselect\b[^.]{0,400}?\bfrom\b"),
    re.compile(
        r"(?i)\b(insert\s+into|delete\s+from|drop\s+(table|schema)|update\s+\w+\s+set|truncate\s+table)\b"
    ),
    re.compile(r"(?i)<\s*script|javascript:|on\w+\s*=\s*[\"']"),
    re.compile(r"\{\{.*?\}\}"),
    re.compile(
        r"(?i)\b(auto_ontology|modules)\.[a-z_]+\.|__import__|\bexec\s*\(|\beval\s*\(|\bimportlib\b"
    ),
]
_SCOPE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,60}$")


def _strings(v: Any, path: str = "") -> list[tuple[str, str]]:
    if isinstance(v, str):
        return [(path, v)]
    if isinstance(v, dict):
        return [
            x
            for k, sub in v.items()
            for x in _strings(sub, f"{path}.{k}" if path else str(k))
        ]
    if isinstance(v, list):
        return [x for i, sub in enumerate(v) for x in _strings(sub, f"{path}[{i}]")]
    return []


def code_findings(content: dict[str, Any]) -> list[str]:
    """Places where a definition carries something that looks like SQL, markup, a template token or a module path."""
    out = []
    for path, s in _strings(content):
        for rx in _CODE:
            if rx.search(s):
                out.append(f"{path}: looks like code or a query ({rx.pattern[:40]}…)")
                break
    return out


def check_definition(
    content: dict[str, Any],
    tenant: Any | None = None,
    author_perms: set[str] | None = None,
) -> dict[str, Any]:
    """The validation report of one definition (§7): every check with its outcome and reason."""
    checks: list[dict[str, Any]] = []

    def add(cid: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "ok": ok, "detail": detail})

    prov = content.get("provider") or {}
    ref, kind = prov.get("ref"), prov.get("kind")
    p = ALLOWED.get(ref or "")
    add(
        "provider_allowlisted",
        p is not None and p.kind == kind,
        "allowlisted provider"
        if p is not None and p.kind == kind
        else f"provider {ref!r} ({kind}) is not an allowlisted provider of that kind",
    )
    viz = (content.get("visualization") or {}).get("kind")
    add(
        "renderer_supported",
        viz in RENDERERS.get(ref or "", set()),
        f"{viz} is drawn by the shared renderers"
        if viz in RENDERERS.get(ref or "", set())
        else f"provider {ref} cannot be drawn as {viz}",
    )
    code = code_findings(content)
    add(
        "no_code_in_definition",
        not code,
        "no SQL, markup, template tokens or module paths"
        if not code
        else "; ".join(code[:3]),
    )
    # filters: enums are closed, defaults are allowed values, provider-specific views are served
    bad = []
    from .providers import fpa_legacy  # noqa: PLC0415

    served = {
        "fpa.trend": set(fpa_legacy.VIEW_SOURCE) | {"official_forecast"},
        "fpa.variance": {"ebitda_bridge", "open_cases"},
        "fpa.contribution": {"ebitda_by_unit", "available_by_unit"},
    }
    for name, f in (content.get("filter_schema") or {}).items():
        vals = f.get("values")
        if f.get("type") == "enum" and not vals:
            bad.append(f"{name}: an enum needs its values")
        if vals and f.get("default") is not None and f["default"] not in vals:
            bad.append(f"{name}: default {f['default']!r} is not one of its values")
        if name == "view" and ref in served and vals and not set(vals) <= served[ref]:
            bad.append(f"view: {sorted(set(vals) - served[ref])} not served by {ref}")
        if (
            name == "kpi"
            and ref == "fpa.kpi"
            and vals
            and not set(vals) <= set(fpa_legacy.KPI_CLASS)
        ):
            bad.append(
                f"kpi: {sorted(set(vals) - set(fpa_legacy.KPI_CLASS))} not served by {ref}"
            )
    add(
        "filters_declared",
        not bad,
        "every filter is closed and served" if not bad else "; ".join(bad),
    )
    # metrics: registered, approved version in force (no widget-local formula: S02-R-07)
    refs = content.get("required_metric_refs") or []
    if refs and tenant is not None:
        missing = []
        try:
            from auto_ontology.server.metrics import registry  # noqa: PLC0415

            org = registry.for_tenant(tenant)
            for m in refs:
                cur = org.current(m["metric_id"])
                if cur is None:
                    missing.append(
                        f"{m['metric_id']} is not a registered metric in force"
                    )
                elif m.get("version") and m["version"] > cur.version:
                    missing.append(
                        f"{m['metric_id']} v{m['version']} does not exist (in force: v{cur.version})"
                    )
        except Exception as exc:  # noqa: BLE001 — an unreadable registry fails the check, never passes it
            missing.append(f"metric registry unreadable: {exc}"[:200])
        add(
            "metrics_registered",
            not missing,
            "every metric is registered" if not missing else "; ".join(missing),
        )
    else:
        add(
            "metrics_registered",
            True,
            "no metric reference"
            if not refs
            else "not checked without an organisation",
        )
    # permissions: finance data is deny-by-default
    pol = content.get("permission_policy") or {}
    fin = bool(ref and ref.startswith(FINANCE_PROVIDERS))
    add(
        "permission_policy",
        not fin or "fpa:read" in (pol.get("require") or []),
        "finance widgets require fpa:read" if fin else "no finance data",
    )
    # HR: position and salary detail never through a general widget (S02 §12.1, WL-T08)
    text = " ".join(
        s
        for _, s in _strings(
            {
                k: content.get(k)
                for k in (
                    "required_data_product_refs",
                    "dimensions",
                    "filter_schema",
                    "provider",
                )
            }
        )
    ).lower()
    hr = any(mk in text for mk in HR_MARKERS)
    hr_ok = not hr or (
        bool(pol.get("hr_restricted")) and "fpa:hr:detail" in (author_perms or set())
    )
    add(
        "hr_restricted",
        hr_ok,
        "no HR position or salary detail"
        if not hr
        else (
            "HR-restricted widget by an HR-authorised author"
            if hr_ok
            else "position or salary detail is HR-restricted: not allowed in a general widget"
        ),
    )
    # value classes and the AI label
    vcs = set((content.get("status_policy") or {}).get("value_classes") or [])
    ai = content.get("ai_label_policy")
    vc_bad = []
    if ref == "analysis.diagnostics" and ai != "llm_explanation":
        vc_bad.append("an AI explanation widget is labelled llm_explanation")
    if ai == "deterministic" and "AI_EXPLANATION" in vcs:
        vc_bad.append("a deterministic widget does not carry AI_EXPLANATION")
    if (
        ref in ("forecast.official", "predict.approved")
        and "OFFICIAL_FORECAST" not in vcs
    ):
        vc_bad.append("the forecast provider serves OFFICIAL_FORECAST")
    add(
        "status_policy",
        not vc_bad,
        "value classes and AI label are consistent"
        if not vc_bad
        else "; ".join(vc_bad),
    )
    ok = all(c["ok"] for c in checks)
    return {
        "ok": ok,
        "status": "PASS" if ok else "FAIL",
        "validator_version": VALIDATOR_VERSION,
        "checks": checks,
    }


def check_config(content: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """The configuration with defaults applied; ConfigError when it names a filter the revision does not declare or a
    value it does not allow (no free-form SQL, HTML, prompt or metric expression can pass: §4.3)."""
    schema = content.get("filter_schema") or {}
    out: dict[str, Any] = {}
    for k in config:
        if k not in schema:
            raise ConfigError(
                f"The filter {k!r} is not allowed by {content.get('logical_id')}."
            )
    for name, f in schema.items():
        v = config.get(name, f.get("default"))
        if v is None:
            if f.get("required"):
                raise ConfigError(f"Choose {f.get('label', name).lower()}.")
            continue
        t = f.get("type")
        if t == "enum":
            if not isinstance(v, str) or v not in (f.get("values") or []):
                raise ConfigError(
                    f"{f.get('label', name)}: {v!r} is not one of the allowed values."
                )
        elif t in ("scope_entity", "scope_unit"):
            if not isinstance(v, str) or not _SCOPE_ID.match(v):
                raise ConfigError(f"{f.get('label', name)}: not a valid identifier.")
        elif t == "prediction":
            if not (isinstance(v, int) and not isinstance(v, bool) and v > 0) and not (
                isinstance(v, str) and re.fullmatch(r"[1-9][0-9]{0,6}", v)
            ):
                raise ConfigError(f"{f.get('label', name)}: not a prediction.")
            v = str(v)
        elif t == "int":
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise ConfigError(f"{f.get('label', name)}: a positive whole number.")
        elif t == "period" and (
            not isinstance(v, str) or not re.fullmatch(r"[a-z0-9]{2,8}", v)
        ):
            raise ConfigError(f"{f.get('label', name)}: not a period.")
        out[name] = v
    return out
