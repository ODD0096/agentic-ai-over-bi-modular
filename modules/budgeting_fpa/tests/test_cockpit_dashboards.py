"""Budgeting & FP&A's cockpit part (the FP&A cockpit, merged into the module on 20 Nov 2026): its dashboards render in
the platform's PackDashboard (ECL) look (owner, 18 Nov 2026; the cockpit look of 17 Nov stays in the code and returns
with ``layout: cockpit``), every entity of the cockpit part of the contract is bound for Corvane, and every detail tile
(drawn only in a pop-up) reads SQL, except the module's own interactive tiles."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _y(p: Path):
    return yaml.safe_load(p.read_text())


def test_module_uses_the_platform_look_and_keeps_the_cockpit_look_available():
    man = _y(ROOT / "module.yaml")
    assert (
        man.get("layout") != "cockpit"
        and (man["parts"]["cockpit"]).get("layout") != "cockpit"
    )
    assert (ROOT.parents[1] / "frontend" / "components" / "fpaCockpit").is_dir()


def test_every_contract_entity_is_bound_for_corvane():
    entities = set(_y(ROOT / "data" / "contract.cockpit.yaml")["entities"])
    binding = _y(ROOT / "data" / "bindings" / "corvane_energy_group.yaml")
    assert binding["parts"] == ["cockpit", "ledger"]  # the ledger part since FF-FF-11
    bound = set(re.findall(r"^\s*(\w+) AS NOT MATERIALIZED", binding["with"], re.M))
    assert entities <= bound, entities - bound


def test_detail_tiles_read_sql_and_every_dashboard_states_its_forecast():
    for p in sorted((ROOT / "dashboards").glob("*.yaml")):
        d = _y(p)
        if d.get("part") != "cockpit":
            continue
        # the header's status: the close of the last month (preliminary while it is open), data freshness and the
        # forecast version in force with its status (screen audit, 20 Nov 2026)
        assert [b["label"] for b in d.get("badges", [])] == [
            "Close status",
            "Data freshness",
            "Forecast",
        ], p.name
        for t in d["tiles"]:
            # the scenario planner and the bridge are the module's own interactive tiles: no SQL of their own
            if t.get("detail") and t.get("type") not in ("scenario", "scenario_bridge"):
                assert t.get("sql"), f"{p.name}:{t['id']}"


def test_one_version_vocabulary_and_no_control_that_changes_nothing():
    """A forecast is named by its code and status everywhere ("LE-10 (working)"), never by the month it was made; a
    dashboard whose figures the period or the filters do not move offers neither and names its window."""
    man = _y(ROOT / "module.yaml")
    shared = man["parts"]["cockpit"]["with"]
    assert (
        "' estimate'" not in shared and "version_id || ' (' || status || ')'" in shared
    )
    for name in ("fpa-scenarios", "fpa-cycle", "fpa-data"):
        d = _y(ROOT / "dashboards" / f"{name}.yaml")
        assert (
            d.get("fixed_period") and d.get("filters") == [] and d.get("window_label")
        ), name
    for name in ("fpa-forecast", "fpa-budget-control"):
        d = _y(ROOT / "dashboards" / f"{name}.yaml")
        assert d.get("fixed_period") and d.get("window_label"), name


def test_every_statement_passes_the_read_only_guard():
    """The tenant query guard takes one statement and an allow-list of functions: no semicolon outside a comment (a
    `;` inside a text literal splits the statement), no function off the list such as cardinality."""
    for p in sorted((ROOT / "dashboards").glob("fpa-*.yaml")):
        d = _y(p)
        for t in d["tiles"] + d.get("badges", []):
            body = "\n".join(
                line.split("--", 1)[0] for line in (t.get("sql") or "").splitlines()
            )
            assert ";" not in body and "cardinality(" not in body, (
                f"{p.name}:{t.get('id', t.get('label'))}"
            )


def _tile(dash: str, tid: str) -> dict:
    return next(
        t for t in _y(ROOT / "dashboards" / f"{dash}.yaml")["tiles"] if t["id"] == tid
    )


def test_peer_comparison_compares_and_executive_carries_cash_flow_after_tax():
    """The income statement against budget, prior year and forecast with the gaps; the cash flow and funding tiles left
    Peer Comparison (owner, 20 Nov 2026); the Executive Overview's statements keep the cash flow after income tax."""
    cols = [c["key"] for c in _tile("fpa-statements", "statement")["columns"]]
    assert (
        cols[:6] == ["line", "actual", "budget", "d_budget", "prior", "d_prior"]
        and "d_forecast" in cols
    )
    ids = {t["id"] for t in _y(ROOT / "dashboards" / "fpa-statements.yaml")["tiles"]}
    assert not ids & {"cashflow", "funding"}
    assert (
        "Operating cash flow, after tax" in _tile("fpa-executive", "statements")["sql"]
    )


def test_performance_counts_material_variances_as_the_list_says_and_splits_the_gap_by_driver():
    kp = _tile("fpa-performance", "kpis")["sql"]
    com = _tile("fpa-performance", "commentary")
    # the KPI and the list read the same month; the list says which drivers are not material
    assert "fiscal_period = date_trunc('month', :cur_end::date)" in kp
    assert (
        "fiscal_period = date_trunc('month', :cur_end::date)" in com["sql"]
        and "not material" in com["sql"]
    )
    steps = [
        "Budget",
        "Volume",
        "Price and margin",
        "Cost inflation",
        "Other Opex (unexplained)",
        "Cost of sales",
        "Actual",
    ]
    sql = _tile("fpa-performance", "drivers")["sql"]
    assert all(f"'{s}'" in sql for s in steps)


def test_budget_control_states_its_scope_registers_afes_and_projects_one_way():
    kp = _tile("fpa-budget-control", "kpis")["sql"]
    assert "opex + " in kp and "capex" in kp  # the 4,184 split into what it is
    reg = _tile("fpa-budget-control", "afe_register")
    keys = {c["key"] for c in reg["columns"]}
    assert {
        "approved",
        "supplement_pending",
        "eac",
        "eac_vs_approved",
        "funds_left",
    } <= keys
    # a project is projected by earned value in the burn-down and in the carryover, as the project card judges it
    assert "physical_progress_pct / 100.0" in _tile("fpa-budget-control", "burn")["sql"]
    assert (
        "physical_progress_pct / 100.0"
        in _tile("fpa-budget-control", "carryover")["sql"]
    )
    req = _tile("fpa-budget-control", "requests")
    assert req.get("all_rows") and "r.request_status = 'Pending'" in req["sql"]


def test_cycle_and_data_keep_to_their_question():
    """Data & Configuration shows loads, freshness and mapping only (change requests, flags, the DoA and the AI
    acceptance rate live where they are acted on); every source is in the health table; Cycle marks overdue steps as
    overdue, counts the material variances Performance counts and keeps AFEs apart from opex budget changes."""
    data = _y(ROOT / "dashboards" / "fpa-data.yaml")
    ids = {t["id"] for t in data["tiles"]}
    assert not ids & {"requests", "doa", "flags"} and {"freshness", "failures"} <= ids
    assert "Change requests" not in _tile("fpa-data", "kpis")["sql"]
    assert _tile("fpa-data", "integrations").get("all_rows")
    assert "doa" in {
        t["id"] for t in _y(ROOT / "dashboards" / "fpa-budget-control.yaml")["tiles"]
    }
    assert "Overdue" in _tile("fpa-cycle", "due")["sql"]
    assert "abs(amount_usd_m) > :materiality_abs_usd_m" in _tile("fpa-cycle", "commentary")["sql"]
    assert "FROM afe a" in _tile("fpa-cycle", "afe_cycles")["sql"]


def test_forecast_figures_say_their_version_window_and_definition():
    kp = _tile("fpa-forecast", "kpis")["sql"]
    assert (
        "vname.le AS tag" in kp
        and "'Forecast error, last month'" in kp
        and "'Forecast accuracy'" not in kp
    )
    sql = _tile("fpa-forecast", "metrics")["sql"]
    # the plan of the same months is said; the pre-tax cash flow series named so; one name for production and Opex
    assert "plan_basis" in sql and "Operating cash flow, before tax" in sql
    assert (
        "'Upstream production, 12-month avg'" in sql
        and "'Opex (operating cost + G&A)'" in sql
    )


def test_every_tile_fits_the_read_only_guard_once_composed():
    """Each tile's SQL, composed as the app composes it (the binding's CTEs, the part's shared CTEs, the tile), stays
    under the read-only guard's 20,000 characters: above it the app shows "This tile could not be read: empty or too
    long" (FF-V-02, 22 Nov 2026: the variance tree reached 21,620 before its comments moved out of the SQL)."""
    from datetime import date
    from types import SimpleNamespace

    from auto_ontology.server.packs import dashboards

    pack = dashboards._folder_pack(
        SimpleNamespace(
            tenant_id="corvane_energy_group", modules=["budgeting_fpa"], profile={}
        )
    )
    values = {
        **(pack.get("thresholds") or {}),
        "entity": "all",
        "region": "all",
        **dashboards.windows(date(2026, 10, 31), "ytd"),
    }
    too_long = {
        f"{d['id']}:{t['id']}": n
        for d in pack["dashboards"]
        for t in d.get("tiles", [])
        if t.get("sql") and (n := len(dashboards.render(t["sql"], values))) > 20_000
    }
    assert not too_long, too_long


def test_ve_p1_04_flagged_postings_are_not_presented_as_found_by_ai():
    """VE-P1-04 (FF-V-07): the flagged-posting register does not record whether a rule, a model or a person flagged a
    posting or wrote its fix (it is loaded with the data), so no tile or KPI says an agent or AI found it."""
    anom = _tile("fpa-performance", "anom")
    assert "Agent" not in anom["subtitle"] and "not recorded" in anom["subtitle"]
    kp = _tile("fpa-performance", "kpis")
    assert "AI suggestions" not in kp["sql"] and "'Suggested fixes accepted'" in kp["sql"]
    assert "who flagged them is not recorded" in kp["sql"]
