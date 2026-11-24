"""External driver discovery (Predictive Admin V3, slice 6), behind the organisation's switch `external_discovery`.

Allowlisted public providers only. A live search reads the provider's own public catalog over HTTPS (bounded time, one
cached copy per day) and filters it **here**: what a person types, and anything from the organisation's tables or
figures, is never sent to a provider.

- NASA POWER: the monthly parameter catalog (name, definition, unit); values are per location, chosen at mapping.
- ECB Data Portal: the euro foreign exchange reference rates, monthly averages (EXR), with the latest observation.
- World Bank Pink Sheet: a curated entry; the Pink Sheet is a published spreadsheet, not a searchable API.
- US EIA Open Data: needs an API key under EIA's terms of service; without `EIA_API_KEY` it is not configured.

A result can be proposed as a candidate driver, with a reason. A candidate then goes through the flow in the
specification — data owner review, licence and access check, connector mapping, historical as-of alignment, incremental
backtest, approval of the driver, versioned retrain and approval — and **never enters a model by being proposed**. In
this release the first two steps take a recorded decision; the later ones are not built, the candidate says so, and no
external series is fetched into a model.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any

import httpx
from fastapi import HTTPException

from . import governance, store
from .placement import _name

TIMEOUT = 8.0
TTL = 24 * 3600
_cache: dict[str, tuple[float, Any]] = {}

PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "eia",
        "name": "US EIA Open Data",
        "provider": "US Energy Information Administration",
        "url": "https://www.eia.gov/opendata/",
        "families": [
            "Brent / WTI crude prices",
            "Natural gas",
            "Product prices",
            "Production and stocks",
        ],
        "category": "energy",
        "licence": "EIA API Terms of Service: attribution and access terms apply; not a blanket open licence.",
        "access": "Free API key from EIA (EIA_API_KEY on the server).",
    },
    {
        "id": "worldbank",
        "name": "World Bank Pink Sheet",
        "provider": "World Bank Commodity Markets",
        "url": "https://www.worldbank.org/en/research/commodity-markets",
        "families": ["Monthly oil, gas and coal prices", "Metals", "Agriculture"],
        "category": "commodities",
        "licence": "Typically CC BY 4.0 unless labelled otherwise; attribution required; third-party series carved out.",
        "access": "A published monthly spreadsheet; no searchable API.",
    },
    {
        "id": "ecb",
        "name": "ECB Data Portal",
        "provider": "European Central Bank",
        "url": "https://data.ecb.europa.eu/help/api/data",
        "families": ["Euro FX reference rates", "Macroeconomic series"],
        "category": "fx",
        "licence": "ECB statistics re-use conditions: check the dataset's terms before use.",
        "access": "Public SDMX API, no key.",
    },
    {
        "id": "nasa",
        "name": "NASA POWER",
        "provider": "NASA Langley Research Center",
        "url": "https://power.larc.nasa.gov/docs/services/api/temporal/daily/",
        "families": ["Temperature", "Wind", "Solar irradiance", "Precipitation"],
        "category": "weather",
        "licence": "Verify NASA POWER attribution and conditions for the parameters used.",
        "access": "Public API, no key; values per location (latitude, longitude).",
    },
]
FLOW = [
    ("proposed", "Proposed"),
    ("owner_review", "Data owner review"),
    ("licence", "Licence and access check"),
    ("mapping", "Connector mapping"),
    ("asof", "Historical as-of alignment"),
    ("backtest", "Incremental backtest"),
    ("approved", "Approve external driver"),
    ("retrain", "Versioned retrain and approval"),
]
DECIDABLE = ("owner_review", "licence")
# the later steps of the flow are not built in this release: each says what that means for the candidate
NOT_BUILT = {
    "mapping": "Not built yet: no connector fetches the series.",
    "asof": "Not built yet: no point-in-time copy of the series is kept.",
    "backtest": "Not built yet: no model has been tested with this driver.",
    "approved": "Not possible before a backtest with the driver.",
    "retrain": "Not possible before the driver is approved; the model in production stays as it is.",
}

DDL = """
CREATE TABLE IF NOT EXISTS pi_external_candidate (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    provider text NOT NULL, series_id text NOT NULL, name text NOT NULL, url text NOT NULL, licence text NOT NULL,
    status text NOT NULL DEFAULT 'proposed', reason text NOT NULL, proposed_by text NOT NULL,
    decisions jsonb NOT NULL DEFAULT '[]', created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, spec_id, provider, series_id));
"""
_ready = False


def ensure() -> None:
    global _ready
    if not _ready:
        store.q(DDL)
        _ready = True


# ------------------------------------------------------------------------------------------------------------- the switch


def enabled(tenant_id: str) -> bool:
    return bool(store.settings(tenant_id).get("external_discovery"))


def set_enabled(tenant_id: str, actor: str, on: bool, reason: str) -> dict[str, Any]:
    governance.need(tenant_id, actor, "admin")
    reason = governance._reason(reason)
    store.q(
        """INSERT INTO pi_setting (tenant_id, config, updated_by) VALUES (%s,%s,%s)
               ON CONFLICT (tenant_id) DO UPDATE SET config = pi_setting.config || EXCLUDED.config,
               updated_by=EXCLUDED.updated_by, updated_at=now()""",
        (tenant_id, store.j({"external_discovery": on}), actor),
    )
    store.audit(
        tenant_id,
        actor,
        "external_discovery_switched",
        "setting",
        None,
        {"on": on, "reason": reason},
    )
    return {"enabled": on}


# ------------------------------------------------------------------------------------------------------- provider catalogs


def _get(key: str, url: str) -> Any:
    """One provider catalog, fetched with a bounded timeout and kept for a day."""
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    r = httpx.get(
        url,
        timeout=TIMEOUT,
        headers={"User-Agent": "Frontier-Finance-driver-discovery"},
    )
    r.raise_for_status()
    data = r.json()
    _cache[key] = (time.time(), data)
    return data


def _nasa() -> list[dict[str, Any]]:
    cat = _get(
        "nasa",
        "https://power.larc.nasa.gov/api/system/manager/parameters?community=RE&temporal=monthly",
    )
    return [
        {
            "series_id": k,
            "name": v.get("name") or k,
            "description": v.get("definition") or "",
            "unit": v.get("units"),
            "frequency": "Monthly",
            "geography": "Any location (latitude, longitude)",
            "history": "From 1981",
            "latest": None,
            "kind": (v.get("type") or "").lower(),
            "url": f"https://power.larc.nasa.gov/parameters/?parameter={k}",
        }
        for k, v in cat.items()
        # the per-hour-of-day variants (T2M_00 … T2M_23) are not monthly drivers
        if not re.search(r"_\d\d$", k)
    ]


def _ecb() -> list[dict[str, Any]]:
    d = _get(
        "ecb",
        "https://data-api.ecb.europa.eu/service/data/EXR/M..EUR.SP00.A?format=jsondata&lastNObservations=1",
    )
    dims = d["structure"]["dimensions"]["series"]
    cur = next(x for x in dims if x["id"] == "CURRENCY")["values"]
    ci = [x["id"] for x in dims].index("CURRENCY")
    periods = d["structure"]["dimensions"]["observation"][0]["values"]
    out = []
    for key, s in d["dataSets"][0]["series"].items():
        c = cur[int(key.split(":")[ci])]
        obs = s.get("observations") or {}
        idx, val = next(iter(obs.items()), (None, [None]))
        latest = (
            {"period": periods[int(idx)]["id"], "value": val[0]}
            if idx is not None
            else None
        )
        out.append(
            {
                "series_id": f"EXR.M.{c['id']}.EUR.SP00.A",
                "name": f"{c['name']} per euro, monthly average",
                "description": f"ECB euro foreign exchange reference rate: {c['name']} ({c['id']}) per EUR.",
                "unit": f"{c['id']} per EUR",
                "frequency": "Monthly",
                "geography": "Euro area",
                "history": "From 1999",
                "latest": latest,
                "kind": "fx",
                "url": f"https://data.ecb.europa.eu/data/datasets/EXR/EXR.M.{c['id']}.EUR.SP00.A",
            }
        )
    return out


LIVE = {"nasa": _nasa, "ecb": _ecb}


def _words(q: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (q or "").lower())[:8] if len(w) > 1]


def _match(row: dict[str, Any], words: list[str]) -> list[str]:
    hay = f"{row['name']} {row['description']} {row.get('series_id', '')} {row.get('kind', '')}".lower()
    return [w for w in words if w in hay]


def _score(row: dict[str, Any], matched: list[str]) -> int:
    """More matched words first; among those, words in the name before words only in the description."""
    name = row["name"].lower()
    return 10 * len(matched) + sum(1 for w in matched if w in name)


def providers(tenant_id: str) -> dict[str, Any]:
    on = enabled(tenant_id)
    out = []
    for p in PROVIDERS:
        if not on:
            state, why = (
                "off",
                "External discovery is switched off for your organisation.",
            )
        elif p["id"] == "eia":
            state, why = (
                (
                    "not_built",
                    "Live search of EIA routes is not built yet; browse the official portal.",
                )
                if os.environ.get("EIA_API_KEY")
                else ("not_configured", "Needs an EIA API key on the server.")
            )
        elif p["id"] == "worldbank":
            state, why = (
                "no_api",
                "The Pink Sheet is a published spreadsheet; there is no catalog to search.",
            )
        else:
            state, why = (
                "live",
                "Searches the provider's public catalog, filtered here.",
            )
        out.append({**p, "state": state, "state_detail": why})
    return {
        "enabled": on,
        "providers": out,
        "privacy": "What you type is matched here against the providers' public catalogs; nothing from your "
        "organisation is sent to them.",
    }


def search(tenant_id: str, q: str, category: str | None) -> dict[str, Any]:
    """Matching series per live provider, with each provider's state; curated providers are listed, not searched."""
    prov = providers(tenant_id)
    if not prov["enabled"]:
        raise HTTPException(
            409, "External discovery is switched off for your organisation."
        )
    words = _words(q)
    results, states = [], []
    for p in prov["providers"]:
        if category and p["category"] != category:
            continue
        st = {
            "id": p["id"],
            "state": p["state"],
            "detail": p["state_detail"],
            "count": 0,
        }
        if p["state"] == "live" and words:
            try:
                rows = LIVE[p["id"]]()
                hits = [(r, _match(r, words)) for r in rows]
                hits = sorted(
                    [h for h in hits if h[1]], key=lambda h: -_score(h[0], h[1])
                )[:12]
                for r, m in hits:
                    results.append(
                        {
                            **r,
                            "provider": p["id"],
                            "provider_name": p["name"],
                            "licence": p["licence"],
                            "access": p["access"],
                            "matched": m,
                        }
                    )
                st["count"] = len(hits)
            except httpx.TimeoutException:
                st.update(
                    state="timeout",
                    detail=f"{p['name']} did not answer within {TIMEOUT:.0f} seconds.",
                )
            except Exception as exc:  # noqa: BLE001 — a provider error is shown, never hidden
                st.update(
                    state="error",
                    detail=f"{p['name']} could not be read: {type(exc).__name__}.",
                )
        states.append(st)
    return {
        "query": " ".join(words),
        "results": results,
        "providers": states,
        "privacy": prov["privacy"],
    }


# ------------------------------------------------------------------------------------------------------------- candidates


def _flow(c: dict[str, Any]) -> list[dict[str, Any]]:
    done = {d["step"]: d for d in c.get("decisions") or []}
    out, blocked = [], c["status"] == "rejected"
    for step, label in FLOW:
        if step == "proposed":
            out.append(
                {
                    "step": step,
                    "label": label,
                    "state": "done",
                    "detail": f"By {_name(c['proposed_by'])}: {c['reason']}",
                }
            )
        elif step in done:
            d = done[step]
            out.append(
                {
                    "step": step,
                    "label": label,
                    "state": "done" if d["decision"] == "approve" else "rejected",
                    "detail": f"{d['decision'].capitalize()}d by {_name(d['by'])}: {d['reason']}",
                }
            )
        elif step in DECIDABLE:
            out.append(
                {
                    "step": step,
                    "label": label,
                    "state": "blocked" if blocked else "waiting",
                    "detail": "Waits for an administrator's recorded decision.",
                }
            )
        else:
            out.append(
                {
                    "step": step,
                    "label": label,
                    "state": "not_built",
                    "detail": NOT_BUILT[step],
                }
            )
    return out


def candidates(tenant_id: str, spec_id: int | None) -> list[dict[str, Any]]:
    ensure()
    rows = store.q(
        """SELECT * FROM pi_external_candidate WHERE tenant_id=%s AND (%s::bigint IS NULL OR spec_id=%s)
                      ORDER BY id DESC""",
        (tenant_id, spec_id, spec_id),
    )
    return [{**r, "flow": _flow(r), "in_model": False} for r in rows]


def propose(tenant_id: str, actor: str, body: dict[str, Any]) -> dict[str, Any]:
    governance.need(tenant_id, actor, "model_developer", "admin")
    if not enabled(tenant_id):
        raise HTTPException(
            409, "External discovery is switched off for your organisation."
        )
    reason = governance._reason(body.get("reason"))
    prov = next((p for p in PROVIDERS if p["id"] == body.get("provider")), None)
    if not prov:
        raise HTTPException(422, "Not an allowlisted provider.")
    spec = store.q(
        "SELECT id FROM pi_spec WHERE id=%s AND tenant_id=%s",
        (body.get("spec_id"), tenant_id),
        one=True,
    )
    if not spec:
        raise HTTPException(404, "No such prediction in your organisation.")
    ensure()
    row = store.q(
        """INSERT INTO pi_external_candidate (tenant_id, spec_id, provider, series_id, name, url, licence, reason,
                                                       proposed_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                     ON CONFLICT (tenant_id, spec_id, provider, series_id) DO NOTHING RETURNING *""",
        (
            tenant_id,
            spec["id"],
            prov["id"],
            str(body.get("series_id"))[:120],
            str(body.get("name"))[:200],
            str(body.get("url") or prov["url"])[:400],
            prov["licence"],
            reason,
            actor,
        ),
        one=True,
    )
    if not row:
        raise HTTPException(
            409, "This series is already a candidate for this prediction."
        )
    store.audit(
        tenant_id,
        actor,
        "external_candidate_proposed",
        "external_candidate",
        row["id"],
        {
            "provider": prov["id"],
            "series": row["series_id"],
            "spec": spec["id"],
            "reason": reason,
        },
    )
    return {**row, "flow": _flow(row), "in_model": False}


def decide(
    tenant_id: str, actor: str, cid: int, step: str, decision: str, reason: str
) -> dict[str, Any]:
    governance.need(tenant_id, actor, "admin")
    reason = governance._reason(reason)
    if step not in DECIDABLE or decision not in ("approve", "reject"):
        raise HTTPException(
            422,
            "Only the data owner review and the licence check take a decision in this release.",
        )
    ensure()
    c = store.q(
        "SELECT * FROM pi_external_candidate WHERE id=%s AND tenant_id=%s",
        (cid, tenant_id),
        one=True,
    )
    if not c:
        raise HTTPException(404, "No such candidate.")
    if c["status"] == "rejected":
        raise HTTPException(409, "This candidate was rejected.")
    done = {d["step"] for d in c["decisions"] or []}
    if step in done:
        raise HTTPException(409, "This step already has a decision.")
    if step == "licence" and "owner_review" not in done:
        raise HTTPException(409, "The licence check follows the data owner review.")
    decisions = [
        *(c["decisions"] or []),
        {"step": step, "decision": decision, "by": actor, "reason": reason},
    ]
    status = (
        "rejected"
        if decision == "reject"
        else ("licence_checked" if step == "licence" else "owner_reviewed")
    )
    row = store.q(
        "UPDATE pi_external_candidate SET decisions=%s, status=%s WHERE id=%s RETURNING *",
        (store.j(decisions), status, cid),
        one=True,
    )
    store.audit(
        tenant_id,
        actor,
        "external_candidate_decided",
        "external_candidate",
        cid,
        {"step": step, "decision": decision, "reason": reason},
    )
    return {**row, "flow": _flow(row), "in_model": False}
