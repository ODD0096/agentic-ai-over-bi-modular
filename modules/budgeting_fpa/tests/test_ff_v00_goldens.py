# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""FF-V-00 (ROADMAP.md M0): the Halvard goldens against the pure finance engines and the plan adapter.

No database here. The engine tests call ``engine/budget.py`` and ``engine/statements.py`` directly. The adapter tests
(``fpa/model.py``, ``fpa/overview.py``) replace the warehouse and FP&A store reads with the fixture's rows: they are
characterisation tests of the adapter's own logic, NOT integration evidence (the database-backed cockpit cases are in
``test_ff_v00_cockpit_sql.py``).

An open review finding the goldens reproduce is an ``xfail(strict=True)`` naming its review id: it fails today as the
review says, and the day a fix makes it pass the suite turns red until the marker is removed with the fix's evidence.
"""

from __future__ import annotations

import json

from types import SimpleNamespace
from typing import Any

import pytest

from dev_tools.fixtures import ff_v00_baseline as ffv

from modules.budgeting_fpa.engine import budget
from modules.budgeting_fpa.engine import statements as S

# a finding fails on its assertion; any other error is not an xfail
REPRODUCED = (AssertionError, pytest.fail.Exception)

FX = ffv.fixture()
G = ffv.goldens()["cases"]
TOL = 1e-6


def _close(got: float | None, want: float, tol: float = TOL) -> bool:
    return got is not None and abs(got - want) <= tol


# ----------------------------------------------------------------------------------------------- the fixture itself


def test_fixture_files_match_the_manifest_hashes():
    for name, recorded in ffv.manifest_hashes().items():
        assert ffv.sha256(name) == recorded, (
            f"{name} changed without a new fixture version and manifest"
        )


def test_every_golden_rederives_from_the_fixture_by_plain_arithmetic():
    assert ffv.check_goldens() == []


# ----------------------------------------------------------------------------------------------- G02, G03, G05: budget engine


def test_g02_variance_bridge_volume_mix_price_ties_to_the_total():
    g = G["G02_variance_bridge"]
    r = budget.variance_bridge(
        g["actual"], g["budget"], FX["bridge_detail"]["same_unit"]
    )
    assert r["total_variance"] == g["total_variance"]
    assert r["components"] == g["components"]


def test_g02_unexplained_difference_stays_in_the_residual():
    g = G["G02_variance_bridge"]["with_unexplained"]
    r = budget.variance_bridge(
        g["actual"], g["budget"], FX["bridge_detail"]["same_unit"]
    )
    assert (
        r["total_variance"] == g["total_variance"]
        and r["components"]["residual"] == g["residual"]
    )


@pytest.mark.parametrize(
    "case",
    G["G02_variance_bridge"]["materiality"],
    ids=lambda c: f"{c['variance']}_of_{c['budget']}",
)
def test_g02_materiality_needs_both_tests(case: dict[str, Any]):
    material, _ = budget.materiality(
        case["variance"], case["budget"], case["pct"], case["abs"]
    )
    assert material is case["material"]


def test_g03_mixed_units_never_separate_a_mix():
    g = G["G03_units"]["mixed_unit_bridge"]
    r = budget.variance_bridge(6920, 6550, FX["bridge_detail"]["mixed_units"])
    assert r["components"] == {
        "volume": g["volume"],
        "price": g["price"],
        "mix": None,
        "residual": g["residual"],
    }


def test_g05_a_missing_amount_is_refused_not_read_as_zero():
    with pytest.raises(budget.BudgetEngineError) as exc:
        budget.variance_bridge(None, 100)
    assert exc.value.code == budget.MISSING_INPUT


# ----------------------------------------------------------------------------------------------- G08, G09, G10: statements engine


def _engine_input(eliminations: list[dict[str, Any]] | None = None) -> S.ModelInput:
    st = FX["statements"]
    return S.ModelInput.from_dict(
        {
            "cutoff": st["cutoff"],
            "periods": st["periods"],
            "policies": st["policies"],
            "entities": [
                {
                    "entity_id": e["entity_id"],
                    "opening": e["opening"],
                    "drivers": e["drivers"],
                }
                for e in st["entities"]
            ],
            "workforce": st["workforce"],
            "eliminations": eliminations or [],
        }
    )


P = FX["statements"]["periods"][0]


def test_g08_each_entity_ties_to_the_hand_derived_statements():
    res = S.run(_engine_input())
    for eid, want in G["G08_statements"]["entities"].items():
        lines = res.lines(eid)
        for line in (
            "revenue",
            "cogs",
            "personnel",
            "other_opex",
            "ebitda",
            "net_profit",
            "ar",
            "inventory",
            "ap",
            "purchases",
            "collections",
            "supplier_payments",
            "payroll_paid",
            "cfo",
            "closing_cash",
            "equity",
        ):
            assert _close(lines[line][P], want[line]), (
                eid,
                line,
                lines[line][P],
                want[line],
            )
        assets = sum(lines[x][P] for x in S.ASSET_LINES)
        liab_eq = sum(lines[x][P] for x in S.LIABILITY_LINES + S.EQUITY_LINES)
        assert _close(assets, want["total_assets"]) and _close(
            liab_eq, want["liabilities_and_equity"]
        )
    assert res.ok, [c for c in res.checks if c["status"] != "PASS"]


def test_g08_group_is_the_sum_of_the_entities_without_eliminations():
    group = S.run(_engine_input()).group
    for line, want in G["G08_statements"]["group_gross"].items():
        if line != "derivation":
            assert _close(group[line][P], want), (line, group[line][P], want)


def test_g09_engine_eliminates_intercompany_sale_and_balances():
    rules = [
        {"rule_id": r["rule_id"], "lines": r["lines"], "amount": r["amount"]}
        for r in FX["statements"]["intercompany"]
    ]
    group = S.run(_engine_input(rules)).group
    for line, want in G["G09_opening_bs_and_intercompany"]["group_net_of_ic"].items():
        if line != "derivation":
            assert _close(group[line][P], want), (line, group[line][P], want)


@pytest.mark.xfail(
    raises=REPRODUCED,
    strict=True,
    reason="FF-V-00-N1 NEW (not in the 20 Nov reviews): an elimination larger than the counterparty's balance is accepted",
)
def test_n1_elimination_beyond_the_counterparty_balance_is_refused():
    """HDN owes HUP 25 (G08: HDN AP 25); eliminating 30 of AR/AP would remove 5 of HUP's third-party payables."""
    rule = {"rule_id": "IC-BAL-TOO-BIG", "lines": ["ar", "ap"], "amount": 30.0}
    with pytest.raises(S.EngineInputError):
        S.run(_engine_input([rule]))


def test_g10_same_input_same_hashes_and_copies_are_independent():
    a, b = _engine_input(), _engine_input()
    assert S.input_hash(a) == S.input_hash(b)
    assert S.result_hash(S.run(a)) == S.result_hash(S.run(b))
    c = a.copy()
    c.entities[0].drivers["revenue"][P] = 999.0
    assert S.input_hash(a) == S.input_hash(b) != S.input_hash(c)


# ----------------------------------------------------------------------------------------------- the plan adapter (stubbed store)

TENANT = "halvard_energy_group"
CUT = FX["statements"]["cutoff"]


class _Source:
    """The warehouse and FP&A store rows the adapter would read, built from fixture.statements (plus a plan status
    and a treasury tax rate a test may change)."""

    def __init__(self) -> None:
        st = FX["statements"]
        self.plan_status = "published"
        self.tax_rate_pct = st["policies"]["tax_rate"] * 100
        self.missing: set[tuple[str, str]] = set()
        # the governed intercompany rules (FF-FF-03): the fixture's internal sale and balance, declared as rules
        self.ic_kind = "rules"
        self.ic_rules = [{"rule_id": r["rule_id"], "seller": r["seller"], "buyer": r["buyer"], "lines": r["lines"],
                          "amount": r["amount"], "pct": None, "entity_id": None, "base_line": None, "periods": None}
                         for r in st["intercompany"]]
        self.pl: list[dict[str, Any]] = []
        self.bs = [
            {
                "entity_id": e["entity_id"],
                "period": CUT,
                "line": k,
                "balance": v,
                "account_id": f"BS-{k}",
            }
            for e in st["entities"]
            for k, v in e["opening"].items()
        ]
        self.drivers = [
            {"driver_id": d, "entity_id": e["entity_id"], "period": p, "value": v}
            for e in st["entities"]
            for d, series in e["drivers"].items()
            for p, v in series.items()
        ]
        self.workforce = [
            {
                "entity_id": eid,
                "bu_id": f"BU-{eid}",
                "department": "ops",
                "period": p,
                **{k: v for k, v in row.items() if k != "opening_fte"},
            }
            for eid, rows in st["workforce"].items()
            for p, row in rows.items()
        ]
        self.headcount = [
            {
                "entity_id": eid,
                "bu_id": f"BU-{eid}",
                "department": "ops",
                "period": CUT,
                "closing_fte": row["opening_fte"],
            }
            for eid, rows in st["workforce"].items()
            for row in rows.values()
        ]

    def q(self, sql: str, params: tuple[Any, ...] = (), one: bool = False) -> Any:
        if "FROM fpa_plan_snapshot" in sql:
            return getattr(self, "snapshot", None)
        if "INSERT INTO fpa_plan_snapshot" in sql:
            if getattr(self, "snapshot", None) is None:
                self.snapshot = {"input": json.loads(params[2]) if isinstance(params[2], str) else params[2]}
            return None
        if "FROM fpa_plan" in sql:
            row = {
                "id": "PLAN-F1",
                "name": "Forecast F1",
                "status": self.plan_status,
                "kind": "forecast",
            }
            return row if one else [row]
        if "FROM fpa_driver_value" in sql:
            return self.drivers
        if "FROM fpa_workforce_plan" in sql:
            return self.workforce
        if "FROM fpa_capex_plan" in sql:
            return []
        if "FROM fpa_ic_declaration" in sql:
            return {"kind": self.ic_kind, "version": 1} if one else [{"kind": self.ic_kind, "version": 1}]
        if "FROM fpa_ic_rule" in sql:
            return self.ic_rules
        raise AssertionError(f"unexpected store query: {sql[:80]}")

    def read(self, tenant_id: str, entity: str) -> list[dict[str, Any]]:
        if entity == "legal_entity":
            return [
                {
                    "entity_id": e["entity_id"],
                    "entity_code": e["entity_id"],
                    "parent_entity_id": None,
                }
                for e in FX["statements"]["entities"]
            ]
        if entity == "pl_actual":
            return self.pl
        if entity == "bs_balance":
            return [
                r for r in self.bs if (r["entity_id"], r["line"]) not in self.missing
            ]
        if entity == "headcount_monthly":
            return self.headcount
        if entity == "company":
            return [{"company_id": "F", "reporting_currency": FX["statements"]["currency"]}]
        if entity == "fx_rate":  # the fixture's monthly actual average rate, as one rate on the month's last day
            return [{"rate_date": f"{r['rate_month'][:7]}-28", "from_currency": r["currency_pair"][:3],
                     "to_currency": r["currency_pair"][3:], "rate": r["actual_average_rate"]} for r in FX["fx"]]
        raise AssertionError(f"unexpected warehouse entity: {entity}")

    def settings(self, tenant_id: str) -> Any:
        pol = FX["statements"]["policies"]
        treasury = SimpleNamespace(
            minimum_cash=pol["cash_floor"],
            facility_limit=pol["facility_limit"],
            facility_rate_pct=pol["facility_rate_pct"],
            debt_rate_pct=pol["debt_rate_pct"],
            tax_rate_pct=self.tax_rate_pct,
            depreciation_rate_annual_pct=pol["depreciation_rate_annual"] * 100,
            auto_repay_facility=True,
            max_net_debt_to_ebitda=None,
            dividend_entity_id=None,
            dividend_schedule={},
            cash_pool_entity_id=None,
        )
        return SimpleNamespace(
            treasury=treasury,
            workforce=SimpleNamespace(bonus_payment_month=pol["bonus_payment_month"]),
            planning=SimpleNamespace(
                default_horizon_months=len(FX["statements"]["periods"]),
                opening_not_applicable={},
            ),
        )


@pytest.fixture
def source(monkeypatch: pytest.MonkeyPatch) -> _Source:
    from auto_ontology.server.fpa import data, model, settings, store

    src = _Source()
    monkeypatch.setattr(data, "cutoff", lambda t: CUT)
    monkeypatch.setattr(
        data, "periods", lambda t: [{"period": CUT, "status": "closed"}]
    )
    monkeypatch.setattr(data, "read", src.read)
    monkeypatch.setattr(store, "q", src.q)
    monkeypatch.setattr(settings, "model", src.settings)
    from auto_ontology.server.fpa import intercompany

    monkeypatch.setattr(intercompany, "_ready", True)
    model.clear()
    yield src
    model.clear()


def test_adapter_on_a_complete_source_reproduces_the_engine_goldens(source: _Source):
    """The adapter's own assembly (no store): opening, drivers, FTE-weighted workforce → the G08 group (gross: this
    source certifies no intercompany, so the adapter's assembly is compared alone)."""
    from auto_ontology.server.fpa import model

    source.ic_kind, source.ic_rules = "none", []
    inp, res = model.run(TENANT, "PLAN-F1")
    assert inp.eliminations == []
    for line in (
        "revenue",
        "ebitda",
        "closing_cash",
        "collections",
        "supplier_payments",
    ):
        assert _close(res.group[line][P], G["G08_statements"]["group_gross"][line]), (
            line
        )


# TS-P0-02 closed by FF-FF-02 (25 Nov 2026): the adapter refuses and names the missing lines
def test_ts_p0_02_missing_opening_lines_are_named_not_zero_filled(source: _Source):
    from auto_ontology.server.fpa import data, model

    case = FX["statements"]["opening_source_rows_missing"]
    source.missing = {(case["entity_id"], line) for line in case["lines"]}
    try:
        inp = model.build_input(TENANT, "PLAN-F1")
    except (S.EngineInputError, data.NeedsSetup):
        return  # refused, naming the gap: the golden behaviour
    opening = inp.entity(case["entity_id"]).opening
    assert all(line not in opening for line in case["lines"]), {
        line: opening.get(line) for line in case["lines"]
    }


# TS-P0-03 closed by FF-FF-03 (25 Nov 2026): the adapter loads the governed elimination rules
def test_ts_p0_03_group_plan_is_net_of_intercompany(source: _Source):
    from auto_ontology.server.fpa import model

    _, res = model.run(TENANT, "PLAN-F1")
    assert _close(
        res.group["revenue"][P],
        G["G09_opening_bs_and_intercompany"]["group_net_of_ic"]["revenue"],
    ), res.group["revenue"][P]


# TS-P0-04 closed by FF-FF-04 (25 Nov 2026): a released plan is read from its pinned snapshot
def test_ts_p0_04_a_published_plan_keeps_its_released_input(source: _Source):
    from auto_ontology.server.fpa import model

    released, _ = model.run(TENANT, "PLAN-F1")
    source.tax_rate_pct = 10.0  # Admin changes the tax rate after the release
    model.clear()  # the 60 s cache expires
    again, _ = model.run(TENANT, "PLAN-F1")
    assert S.input_hash(again) == S.input_hash(released)


# TS-P0-01 closed by FF-FF-01 (PR #47, 25 Nov 2026): no group KPI for a BU-only scope
def test_ts_p0_01_bu_only_user_sees_no_group_plan_figures(
    source: _Source, monkeypatch: pytest.MonkeyPatch
):
    from auto_ontology.server.fpa import overview, plans, scope

    monkeypatch.setattr(
        plans, "budget_view", lambda t, s: {"tiles": [], "fiscal_year": 2027}
    )
    ana = next(p for p in FX["people"] if p["user_id"] == "u-ana")
    s = scope.Scope(
        TENANT,
        ana["user_id"],
        {"fpa:read"},
        set(ana["roles"]),
        bus=set(ana["scope"]["bus"]),
    )
    tile = overview._planning(TENANT, s)
    # the tile's revenue and EBITDA are group plan figures (no BU figure exists for BU-RETAIL in the fixture): a
    # BU-only reader must get none, or a labelled not-available
    gross = G["G08_statements"]["group_gross"]
    group_metrics = [
        (m["label"], m["value"])
        for m in tile.get("metrics", [])
        if (m["label"].startswith("Revenue") and m["value"] == gross["revenue"])
        or (m["label"].startswith("EBITDA") and m["value"] == gross["ebitda"])
    ]
    assert not group_metrics, (
        f"group plan figures shown to a BU-only user: {group_metrics}"
    )


# TS-P1-01 closed by FF-FF-05 (25 Nov 2026): entity amounts are translated to the reporting currency first
def test_ts_p1_01_a_eur_entity_is_translated_before_it_is_added(
    source: _Source, monkeypatch: pytest.MonkeyPatch
):
    """Closed-month P&L actuals as the warehouse holds them (pl_actual with a currency) for the September 2026 FX case:
    HUP 300 USD, HDN 100 EUR. Under the fixture's rate policy (P&L at the actual average rate) group revenue is 408 (G06)."""
    from auto_ontology.server.fpa import data, model

    case = FX["fx_case"]
    source.pl = [
        {
            "entity_id": "HUP",
            "period": case["period"],
            "line": "revenue",
            "amount": case["hup_revenue_usd"],
            "currency": "USD",
        },
        {
            "entity_id": case["entity_id"],
            "period": case["period"],
            "line": "revenue",
            "amount": case["amount_local"],
            "currency": case["local_currency"],
        },
    ]
    monkeypatch.setattr(
        data,
        "periods",
        lambda t: [
            {"period": case["period"], "status": "closed"},
            {"period": CUT, "status": "closed"},
        ],
    )
    _, res = model.run(TENANT, "PLAN-F1")
    got = res.actuals["group"][case["period"]]["revenue"]
    assert _close(
        got, G["G06_price_volume_fx"]["fx_translation"]["fx_case_group_revenue_2026_09"]
    ), got


# ----------------------------------------------------------------------------------------------- AUTH (FF-B-01 handover)


def _hierarchy() -> dict[str, Any]:
    """data.hierarchy's shape, built from the fixture's entities, business units and cost centres."""
    bus = {b["bu_id"]: {"entity_id": b["entity_id"]} for b in FX["business_units"]}
    return {
        "entities": {e["entity_id"]: {} for e in FX["legal_entities"]},
        "bus": bus,
        "cost_centers": {
            c["cost_centre_id"]: {"bu_id": c["bu_id"]} for c in FX["cost_centres"]
        },
    }


def test_auth_01b_bu_only_scope_sees_its_bu_and_nothing_else():
    """fpa Scope.allows, the rule every FP&A read filters rows with (AUTH-01b, pure)."""
    from auto_ontology.server.fpa import scope

    ana = next(p for p in FX["people"] if p["user_id"] == "u-ana")
    s = scope.Scope(
        TENANT,
        ana["user_id"],
        {"fpa:read"},
        set(ana["roles"]),
        bus=set(ana["scope"]["bus"]),
    )
    h = _hierarchy()
    assert s.allows(cost_center_id="CC-RT1", h=h)
    assert not s.allows(cost_center_id="CC-RF1", h=h) and not s.allows(
        cost_center_id="CC-F1", h=h
    )
    assert not s.allows(entity_id="HUP", h=h) and not s.allows(entity_id="HDN", h=h)
    assert s.allowed_entities(h) == []  # no whole entity: no group or entity statements


def test_auth_03b_revoked_user_with_empty_scope_sees_nothing():
    from auto_ontology.server.fpa import scope

    rev = next(p for p in FX["people"] if p["user_id"] == "u-rev")
    s = scope.Scope(TENANT, rev["user_id"], set(), set(rev["roles"]))
    h = _hierarchy()
    assert s.empty and not any(s.allows(entity_id=e, h=h) for e in h["entities"])
    assert s.filter([{"entity_id": "HUP"}, {"bu_id": "BU-RETAIL"}], h) == []


# ----------------------------------------------------------------------------------------------- VE-P0-02 (pack composition)


def test_ve_p0_02_both_parts_bound_cockpit_tiles_get_the_cockpit_shared_ctes(
    monkeypatch: pytest.MonkeyPatch,
):
    """VE-P0-02 (closed in FF-V-03): with a binding that provides BOTH parts, every SQL dashboard of the module is a
    cockpit one and gets the cockpit part's shared CTEs; the test below adds a ledger-part SQL dashboard first."""
    from types import SimpleNamespace as NS

    from auto_ontology.server.packs import dashboards
    from modules._platform import registry

    m = registry.get("budgeting_fpa")
    corvane = m.binding("corvane_energy_group")
    both = {
        **corvane,
        "tenant_id": "halvard_energy_group",
        "parts": ["ledger", "cockpit"],
    }
    monkeypatch.setattr(
        type(m),
        "binding",
        lambda self, t: both if t == "halvard_energy_group" else None,
    )
    pack = dashboards._folder_pack(
        NS(tenant_id="halvard_energy_group", modules=["budgeting_fpa"], profile={})
    )
    sql_dashes = [
        d for d in pack["dashboards"] if any(t.get("sql") for t in d.get("tiles", []))
    ]
    assert sql_dashes and all(d.get("part") == "cockpit" for d in sql_dashes)
    perf = next(d for d in pack["dashboards"] if d["id"] == "fpa-performance")
    kpis = next(t for t in perf["tiles"] if t["id"] == "kpis")
    assert (
        "cc AS (" in kpis["sql"] and "ver AS (" in kpis["sql"]
    )  # the cockpit part's shared CTEs, not the ledger's


# TS-P0-04 closed by FF-FF-04 (25 Nov 2026): a released plan is read from its pinned snapshot
def test_ts_p0_04b_closing_a_month_after_release_keeps_the_released_input(
    source: _Source, monkeypatch: pytest.MonkeyPatch
):
    """Stubbed reads (characterisation): December closes after the plan was released at the November cutoff."""
    from auto_ontology.server.fpa import data, model

    released = model.build_input(TENANT, "PLAN-F1")
    new_cut = FX["statements"]["actuals_after_release"]["new_cutoff"]
    source.bs += [{**r, "period": new_cut} for r in source.bs if r["period"] == CUT]
    monkeypatch.setattr(data, "cutoff", lambda t: new_cut)
    monkeypatch.setattr(
        data,
        "periods",
        lambda t: [
            {"period": CUT, "status": "closed"},
            {"period": new_cut, "status": "closed"},
        ],
    )
    model.clear()
    again = model.build_input(TENANT, "PLAN-F1")
    assert (again.cutoff, S.input_hash(again)) == (
        released.cutoff,
        S.input_hash(released),
    )


def test_ve_p0_02_each_dashboard_gets_its_own_parts_shared_ctes(
    monkeypatch: pytest.MonkeyPatch,
):
    """VE-P0-02 (closed in FF-V-03): with a ledger-part SQL dashboard listed first, the cockpit dashboards still get the
    cockpit part's CTEs and the ledger dashboard is composed with its own part's settings (no KeyError on asof_sql)."""
    from types import SimpleNamespace as NS

    from auto_ontology.server.packs import dashboards
    from modules._platform import registry

    m = registry.get("budgeting_fpa")
    both = {
        **m.binding("corvane_energy_group"),
        "tenant_id": "halvard_energy_group",
        "parts": ["ledger", "cockpit"],
    }
    real = type(m).dashboards
    ledger = {
        "id": "ffv00-ledger-sql",
        "part": "ledger",
        "title": "Ledger SQL",
        "tiles": [{"id": "t", "sql": "SELECT 1 AS x"}],
    }
    monkeypatch.setattr(
        type(m),
        "binding",
        lambda self, t: both if t == "halvard_energy_group" else None,
    )
    monkeypatch.setattr(type(m), "dashboards", lambda self: [ledger, *real(self)])
    pack = dashboards._folder_pack(
        NS(tenant_id="halvard_energy_group", modules=["budgeting_fpa"], profile={})
    )
    perf = next(d for d in pack["dashboards"] if d["id"] == "fpa-performance")
    kpis = next(tl for tl in perf["tiles"] if tl["id"] == "kpis")
    assert "cc AS (" in kpis["sql"], (
        "the cockpit tile was composed with the ledger part's shared CTEs"
    )
    led = next(d for d in pack["dashboards"] if d["id"] == "ffv00-ledger-sql")
    assert "cc AS (" not in led["tiles"][0]["sql"]  # the ledger tile does not get the cockpit's CTEs either
    assert pack["asof_sql"]  # the pack's as-of date comes from the part that states one


def test_q1_a_module_is_closed_by_default(monkeypatch: pytest.MonkeyPatch):
    """AUTH-02 (Q1, decided 22 Nov 2026; closed by M7 B-04): a person of another module only (u-tre, treasury) gets no
    budgeting_fpa without a grant. No stored grant for anyone: the state of a newly enabled module."""
    from auto_ontology.server import tenancy
    from auto_ontology.server.packs import admin

    tre = next(p for p in FX["people"] if p["user_id"] == "u-tre")
    monkeypatch.setattr(admin, "module_settings", lambda tid: {})
    monkeypatch.setattr(
        admin, "person_functions", lambda tid, uid: list(tre.get("modules") or [])
    )
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: False)
    monkeypatch.setattr(admin, "_is_cfo", lambda tid, uid: False)
    assert not admin.person_has_module(TENANT, tre["user_id"], "budgeting_fpa"), (
        "a person without a grant may use budgeting_fpa (open by default)"
    )
