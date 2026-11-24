"""Seeding a demo organisation's FP&A store from its plan fixture (``modules/budgeting_fpa/data/fixtures/plan_<t>.json``;
ADR-FPA-007). Idempotent: a second run changes nothing that exists. Everything seeded is fictional and labelled so;
the fixture's own provenance notes (``source``) travel with the drivers.

Order: settings (version 1, from the fixture's policies), business roles and data scopes of the people (by e-mail →
their user id), plan versions (FY approved budget, next FY draft with targets and submissions, the working forecast
with drivers, workforce and capex), the driver register, peers (real SEC set + synthetic fixture), the seven workspace
templates adopted and published by the organisation's administrator, and the scenario presets saved as branches.
"""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from pathlib import Path
from typing import Any

from auto_ontology.server.work import store as wstore
from auto_ontology.server.work import templates

from . import peers, settings, store

logger = logging.getLogger(__name__)
FIXTURES = Path(__file__).resolve().parents[3] / "modules" / "budgeting_fpa" / "data" / "fixtures"
ACTOR = "system:fpa-seed"
FORECAST_PLAN = "plan-forecast-working"


def fixture(tenant_id: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"plan_{tenant_id}.json").read_text())


def seed_settings(tenant_id: str, fx: dict[str, Any]) -> int:
    if settings.current(tenant_id)["version"]:
        return 0
    pol = fx["policies"]
    elim = next((e for e in fx.get("eliminations") or [] if e.get("kind") == "intercompany_balance"), {})
    base = settings.FPAModuleSettings().model_dump()
    base["general"].update({"base_currency": fx.get("currency"), "display_scale": fx.get("amount_scale"),
                            "materiality_pct": pol.get("materiality_pct", 5.0),
                            "materiality_abs": pol.get("materiality_abs")})
    base["treasury"].update({
        "minimum_cash": pol.get("cash_floor"), "facility_limit": pol.get("facility_limit"),
        "facility_rate_pct": pol.get("facility_rate_pct"), "debt_rate_pct": pol.get("debt_rate_pct"),
        "tax_rate_pct": None if pol.get("tax_rate") is None else round(float(pol["tax_rate"]) * 100, 6),
        "depreciation_rate_annual_pct": None if pol.get("depreciation_rate_annual") is None
        else round(float(pol["depreciation_rate_annual"]) * 100, 6),
        "max_net_debt_to_ebitda": pol.get("net_debt_to_ebitda_max"),
        "dividend_entity_id": pol.get("dividend_entity_id"),
        "dividend_schedule": {k: float(v) for k, v in (pol.get("dividend_schedule") or {}).items()},
        "cash_pool_entity_id": pol.get("treasury_entity_id") if pol.get("cash_floor_scope") == "group" else None,
        "cash_pool_asset_account": elim.get("asset_account_id"),
        "cash_pool_liability_account": elim.get("liability_account_id"),
        "auto_repay_facility": bool(pol.get("auto_repay_facility", True)),
        "pr_reserves_budget": bool(pol.get("pr_reserves_budget", True)),
    })
    base["workforce"]["bonus_payment_month"] = int(pol.get("bonus_payment_month", 3))
    base["peer_benchmarking"]["sectors"] = [sc for sc in [_sector(tenant_id)] if sc]
    settings.save(tenant_id, ACTOR, base, "Demo set-up: the fixture's sample policies (fictional company).", 0)
    return 1


def _sector(tenant_id: str) -> str | None:
    from . import scope as sc  # noqa: PLC0415

    return (sc.tenant_of(tenant_id).profile or {}).get("sector")


def seed_people(tenant_id: str, fx: dict[str, Any], ids: dict[str, str]) -> int:
    """Business roles and data scopes of the fixture's people (only those with an account)."""
    n = 0
    with store.tx() as cur:
        for p in fx.get("people") or []:
            uid = ids.get(p["email"].lower())
            if not uid:
                continue
            for r in p.get("roles") or []:
                n += cur.execute("INSERT INTO work_role (tenant_id, user_id, role, assigned_by) VALUES (%s,%s,%s,%s) "
                                 "ON CONFLICT DO NOTHING", (tenant_id, uid, r, ACTOR)).rowcount
            for s in p.get("scope") or []:
                kind = s.get("kind")
                ref = "*" if kind == "all" else s.get("id") or s.get("ref")
                cur.execute("INSERT INTO fpa_scope (tenant_id, user_id, kind, ref, granted_by) VALUES (%s,%s,%s,%s,%s) "
                            "ON CONFLICT DO NOTHING", (tenant_id, uid, kind, ref, ACTOR))
    return n


def _plan(cur: Any, tenant_id: str, pid: str, kind: str, fy: int | None, name: str, status: str, cutoff: str | None) -> bool:
    return bool(cur.execute("INSERT INTO fpa_plan (tenant_id, id, kind, fiscal_year, name, status, cutoff, synthetic, "
                            "created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,true,%s) ON CONFLICT DO NOTHING",
                            (tenant_id, pid, kind, fy, name, status, cutoff, ACTOR)).rowcount)


def seed_plans(tenant_id: str, fx: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    cut = fx.get("cutoff")
    with store.tx() as cur:
        for b in fx.get("budgets") or []:
            pid = f"plan-{b['plan_id'].lower()}"
            status = "approved" if b["status"] == "approved" else "draft"
            name = f"FY{b['fiscal_year']} budget" + (" (approved)" if status == "approved" else " (draft)")
            if not _plan(cur, tenant_id, pid, "budget", b["fiscal_year"], name, status, cut):
                continue
            for ln in b.get("lines") or []:
                cur.execute("INSERT INTO fpa_budget_line (tenant_id, plan_id, entity_id, bu_id, cost_center_id, account_id, line, "
                            "period, amount, owner_email, updated_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                            "ON CONFLICT DO NOTHING",
                            (tenant_id, pid, ln["entity_id"], ln["bu_id"], ln["cost_center_id"], ln["account_id"], ln["line"],
                             ln["period"], Decimal(str(ln["amount"])).quantize(Decimal("0.01")), ln.get("owner_email"), ACTOR))
            for t in b.get("targets") or []:
                cur.execute("INSERT INTO fpa_target (tenant_id, plan_id, bu_id, line, amount, set_by) VALUES (%s,%s,%s,%s,%s,%s) "
                            "ON CONFLICT DO NOTHING", (tenant_id, pid, t["bu_id"], t["line"],
                                                       Decimal(str(t["amount"])).quantize(Decimal("0.01")), ACTOR))
            for sub in b.get("submissions") or []:
                cur.execute("INSERT INTO fpa_submission (tenant_id, plan_id, bu_id, owner_email, state, due, submitted_at, "
                            "line, submitted_amount) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                            (tenant_id, pid, sub["bu_id"], sub.get("owner_email"), sub["state"], sub.get("due"),
                             sub.get("submitted_on"), sub.get("line"),
                             None if sub.get("submitted_amount") is None
                             else Decimal(str(sub["submitted_amount"])).quantize(Decimal("0.01"))))
            out[pid] = len(b.get("lines") or [])
        if _plan(cur, tenant_id, FORECAST_PLAN, "forecast", int(cut[:4]) if cut else None,
                              f"Rolling forecast · actuals to {cut} (working draft)", "draft", cut):
            for d in fx.get("drivers") or []:
                for per, v in (d.get("values") or {}).items():
                    cur.execute("INSERT INTO fpa_driver_value (tenant_id, plan_id, driver_id, entity_id, period, value) "
                                "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                                (tenant_id, FORECAST_PLAN, d["driver_id"], d.get("entity_id") or "*", per, float(v)))
            for r in fx.get("workforce_plan") or []:
                cur.execute("INSERT INTO fpa_workforce_plan (tenant_id, plan_id, entity_id, bu_id, department, period, hires, exits, "
                            "transfers_in, transfers_out, cost_per_fte_month, benefits_pct, bonus_pct) VALUES "
                            "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                            (tenant_id, FORECAST_PLAN, r["entity_id"], r["bu_id"], r["department"], r["period"], r["hires"],
                             r["exits"], r["transfers_in"], r["transfers_out"], r["cost_per_fte_month"], r["benefits_pct"],
                             r["bonus_pct"]))
            for r in fx.get("capex_plan") or []:
                cur.execute("INSERT INTO fpa_capex_plan (tenant_id, plan_id, entity_id, period, project, amount) "
                            "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, plan_id, entity_id, period, project) "
                            "DO UPDATE SET amount = fpa_capex_plan.amount + EXCLUDED.amount",
                            (tenant_id, FORECAST_PLAN, r["entity_id"], r["period"], r["project"],
                             Decimal(str(r["amount"])).quantize(Decimal("0.01"))))
            out[FORECAST_PLAN] = "created"
        for d in fx.get("drivers") or []:
            section = d.get("section") or "operations"
            cur.execute("INSERT INTO fpa_driver (tenant_id, driver_id, entity_id, name, section, unit, owner_role, min_value, "
                        "max_value, exposure, source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (tenant_id, d["driver_id"], d.get("entity_id") or "*", d["name"], section, d["unit"],
                         d.get("owner_role"), d.get("min"), d.get("max") if d.get("max") not in (0, 0.0) or d.get("min")
                         else None, d.get("exposure"), d.get("source")))
    # the approved budget is frozen with its content hash (as gate G5 would have done)
    from . import plans  # noqa: PLC0415

    for p in store.q("SELECT id FROM fpa_plan WHERE tenant_id=%s AND kind='budget' AND status='approved' AND frozen_hash IS NULL",
                     (tenant_id,)):
        h = plans.plan_hash(tenant_id, p["id"])
        store.q("UPDATE fpa_plan SET frozen_hash=%s, totals=%s, approved_by=%s, approved_at=now() WHERE tenant_id=%s AND id=%s",
                (h, store.j(plans.totals(plans.lines(tenant_id, p["id"]))), ACTOR, tenant_id, p["id"]))
    return out


def seed_templates(tenant_id: str, admin_id: str) -> list[str]:
    """Adopt and publish the module's seven workspace templates as the organisation's administrator."""
    done = []
    have = {r["code"] for r in wstore.q("SELECT code FROM process_template WHERE tenant_id=%s", (tenant_id,))}
    for e in templates.module_catalog(("budgeting_fpa",)):
        if e.get("module_id") != "budgeting_fpa" or "definition" not in e:
            continue
        code = e["definition"]["id"]
        if code in have:
            continue
        t = templates.adopt(tenant_id, admin_id, "budgeting_fpa", e["file"])
        templates.publish(tenant_id, admin_id, t["id"], "Demo set-up: the module's template, unchanged.", t["draft_rev"])
        done.append(code)
    return done


def seed_scenarios(tenant_id: str, fx: dict[str, Any], owner: str) -> list[str]:
    """The fixture's Upside and Downside presets saved as branches on the working forecast (Base is the base)."""
    from . import scope as sc  # noqa: PLC0415
    from . import scenarios  # noqa: PLC0415

    have = {r["name"] for r in store.q("SELECT name FROM fpa_scenario WHERE tenant_id=%s", (tenant_id,))}
    s = sc.of(tenant_id, owner)
    out = []
    for p in fx.get("scenario_presets") or []:
        if p["name"] == "Base" or p["name"] in have or not p.get("deltas"):
            continue
        kind = p["name"].lower() if p["name"].lower() in ("upside", "downside") else "custom"
        r = scenarios.save(tenant_id, s, p["name"], kind, p["deltas"], p.get("note") or p.get("description") or "")
        out.append(r["scenario_id"])
    return out


def seed_tenant(tenant_id: str, ids: dict[str, str], admin_id: str, owner_email: str) -> dict[str, Any]:
    fx = fixture(tenant_id)
    report: dict[str, Any] = {"settings": seed_settings(tenant_id, fx), "roles": seed_people(tenant_id, fx, ids),
                              "plans": seed_plans(tenant_id, fx), "peers": peers.seed(tenant_id, ACTOR),
                              "templates": seed_templates(tenant_id, admin_id)}
    owner = ids.get(owner_email.lower())
    if owner:
        report["scenarios"] = seed_scenarios(tenant_id, fx, owner)
    return report
