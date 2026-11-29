"""Offline checks of the Budgeting & FP&A demo data (no database needed).

- the contract (data/contract.yaml) is DESIGN section 3, column for column;
- both bindings provide every contract entity with exactly the contract's columns (and pass the platform's check);
- the plan fixtures follow DESIGN section 4, use the allowed roles and scopes, and equal the generator's output;
- the generator is deterministic: two runs give identical table rows and byte-identical JSON;
- the generated warehouse reconciles (the in-memory versions of the README's SQL checks) and the reference
  projection keeps the base plan above the minimum cash while the Downside preset breaches it.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "modules" / "budgeting_fpa" / "data"
TENANTS = ("cedarline_group", "qarnet_energy_group")
TYPES = {"text", "period", "date", "timestamp", "integer", "number", "money"}
PL_LINES = {"revenue", "cogs", "personnel", "other_opex", "depreciation", "interest", "tax"}
SECTIONS = {"revenue", "cost_inflation", "working_capital", "capital_financing", "workforce", "operations"}
STATES = {"submitted", "in_progress", "not_started", "returned"}
TODAY = "2026-11-12"


def _load_generator():
    spec = importlib.util.spec_from_file_location("fpa_fixture_generate", DATA / "fixtures" / "generate.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


gen = _load_generator()


@pytest.fixture(scope="module")
def companies():
    return {c.tenant_id: c for c in gen.build_all()}


@pytest.fixture(scope="module")
def contract():
    return yaml.safe_load((DATA / "contract.yaml").read_text())["entities"]


def _design_entities() -> dict[str, list[str]]:
    text = (ROOT / "docs" / "fpa" / "DESIGN.md").read_text()
    section = text.split("## 3.")[1].split("## 4.")[0]
    out = {}
    for m in re.finditer(r"^\|\s*`(\w+)`\s*\|[^|]*\|([^|]+)\|", section, re.M):
        cells = re.sub(r"\s*\([^)]*\)", "", m.group(2))  # drop value lists such as (`PL`/`BS`)
        out[m.group(1)] = [c.strip() for c in cells.split(",")]
    return out


# ------------------------------------------------------------------------------------------------------- contract
def test_contract_is_design_section_3(contract):
    design = _design_entities()
    assert list(contract) == list(design), "entities differ from DESIGN section 3"
    for ent, cols in design.items():
        assert list(contract[ent]["columns"]) == cols, ent
    for ent, spec in contract.items():
        assert spec.get("description") and spec.get("grain"), ent
        assert set(spec["grain"]) <= set(spec["columns"]), ent
        for col, c in spec["columns"].items():
            assert set(c) == {"type", "meaning"}, (ent, col)
            assert c["type"] in TYPES and c["meaning"], (ent, col)


def test_erd_names_every_entity(contract):
    erd = (DATA / "erd.mmd").read_text()
    assert erd.lstrip().startswith("%%") and "erDiagram" in erd
    for ent in contract:
        assert re.search(rf"^\s*{ent.upper()} \{{", erd, re.M), ent


# ------------------------------------------------------------------------------------------------------- bindings
def _ctes(body: str) -> dict[str, str]:
    """Top-level CTEs of a binding's `with:` text, by name (a small parenthesis-aware parser)."""
    out, i = {}, 0
    while True:
        m = re.compile(r"\s*,?\s*(\w+)\s+AS\s+(?:NOT\s+MATERIALIZED\s+)?\(", re.I).match(body, i)
        if not m:
            break
        depth, j = 1, m.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(body[j], 0)
            j += 1
        out[m.group(1)] = body[m.end(): j - 1]
        i = j
    assert not body[i:].strip(), f"unparsed binding text: {body[i:i + 80]!r}"
    return out


def _output_columns(select: str) -> list[str]:
    """The output column names of `SELECT ... FROM` (aliases, or the bare column)."""
    m = re.match(r"\s*SELECT\s+(.*?)\s+FROM\s", select, re.S | re.I)
    assert m, select[:80]
    items, depth, cur = [], 0, ""
    for ch in m.group(1):
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            items.append(cur)
            cur = ""
        else:
            cur += ch
    items.append(cur)
    names = []
    for it in items:
        it = " ".join(it.split())
        alias = re.search(r"\bAS\s+(\w+)$", it, re.I)
        names.append(alias.group(1) if alias else it.split(".")[-1])
    return names


@pytest.mark.parametrize("tenant", TENANTS)
def test_binding_maps_every_contract_column(tenant, contract):
    b = yaml.safe_load((DATA / "bindings" / f"{tenant}.yaml").read_text())
    assert b["tenant_id"] == tenant
    ctes = _ctes(b["with"])
    assert set(ctes) == set(contract), set(ctes) ^ set(contract)
    for ent, spec in contract.items():
        assert _output_columns(ctes[ent]) == list(spec["columns"]), ent
        assert re.search(r"\bFROM\s+(erp_master|erp_gl|erp_proc|erp_ap|hr_core|treasury|market|ops)\.\w+", ctes[ent]), ent


def test_bindings_pass_the_platform_check(contract):
    from modules._platform.contract import Module
    from modules._platform.testing import unbound

    mod = Module(id="budgeting_fpa", path=DATA.parent, manifest={}, contract={"entities": contract})
    assert set(TENANTS) <= set(mod.bindings())
    assert [x for x in unbound(mod) if x.split(":")[0] in TENANTS] == []


@pytest.mark.parametrize("tenant", TENANTS)
def test_binding_reads_only_generated_tables(tenant, companies):
    body = yaml.safe_load((DATA / "bindings" / f"{tenant}.yaml").read_text())["with"]
    tables = companies[tenant].tables
    for ref in set(re.findall(r"\b(?:FROM|JOIN)\s+(\w+\.\w+)", body)):
        assert ref in tables, ref
    columns = {c for t in tables.values() for c, _ in t.columns}
    for word in re.findall(r"\b[a-z]\.(\w+)", body):
        assert word in columns, word


# ------------------------------------------------------------------------------------------------- plan fixtures
@pytest.mark.parametrize("tenant", TENANTS)
def test_plan_fixture_on_disk_is_the_generators_output(tenant, companies):
    on_disk = (DATA / "fixtures" / f"plan_{tenant}.json").read_text(encoding="utf-8")
    assert on_disk == gen.plan_json(companies[tenant]), "run generate.py to refresh the plan fixture"


@pytest.mark.parametrize("tenant", TENANTS)
def test_plan_fixture_follows_design_section_4(tenant, companies):
    plan = json.loads((DATA / "fixtures" / f"plan_{tenant}.json").read_text())
    c = companies[tenant]
    assert plan["synthetic"] is True and "SYNTHETIC" in plan["label"]
    assert plan["tenant_id"] == tenant and plan["cutoff"] == "2026-10"
    assert plan["fixture_version"] == "fpa-fixture-1" and isinstance(plan["seed"], int)
    fwd = [f"2026-{m}" for m in ("11", "12")] + [f"2027-{m:02d}" for m in range(1, 11)]
    assert plan["forward_periods"] == fwd
    t = c.tables
    entities = {r[0] for r in t["erp_master.legal_entity"].rows}
    bus = {r[0] for r in t["erp_master.business_unit"].rows}
    ccs = {r[0] for r in t["erp_master.cost_center"].rows}
    accounts = {r[0]: r[4] for r in t["erp_master.gl_account"].rows}

    pol = plan["policies"]
    for k in ("cash_floor", "tax_rate", "depreciation_rate_annual", "facility_limit", "facility_rate_pct", "materiality_pct",
              "materiality_abs", "pr_reserves_budget", "dividend_schedule"):
        assert k in pol, k
    assert pol["cash_floor"] == {"cedarline_group": 18_000_000, "qarnet_energy_group": 6_000_000_000}[tenant]
    assert all(p in fwd for p in pol["dividend_schedule"])

    for d in plan["drivers"]:
        for k in ("driver_id", "name", "section", "unit", "entity_id", "owner_role", "min", "max", "exposure", "source", "values"):
            assert k in d, (k, d["driver_id"])
        assert d["section"] in SECTIONS and d["owner_role"] in gen.ROLES
        assert list(d["values"]) == fwd, d["driver_id"]
        assert d["entity_id"] is None or d["entity_id"] in entities
    engine = {(d["entity_id"], d["driver_id"]) for d in plan["drivers"] if d["engine_input"]}
    assert len(engine) == sum(1 for d in plan["drivers"] if d["engine_input"]), "duplicate engine driver"
    for e in entities:
        have = {did for ee, did in engine if ee == e}
        assert {"volume", "price"} <= have or "revenue" in have, e
        assert {"cogs_pct", "other_opex", "inflation_pct", "dso_days", "dio_days", "dpo_days", "scheduled_repayment"} <= have, e

    for w in plan["workforce_plan"]:
        assert set(w) == {"entity_id", "bu_id", "department", "period", "hires", "exits", "transfers_in", "transfers_out",
                          "cost_per_fte_month", "benefits_pct", "bonus_pct"}
        assert w["entity_id"] in entities and w["bu_id"] in bus and w["period"] in fwd

    budgets = {b["plan_id"]: b for b in plan["budgets"]}
    approved, draft = budgets["FY2026-approved"], budgets["FY2027-draft"]
    assert approved["status"] == "approved" and approved["fiscal_year"] == 2026
    for ln in approved["lines"] + draft["lines"]:
        assert set(ln) == {"entity_id", "bu_id", "cost_center_id", "account_id", "line", "period", "amount", "owner_email"}
        assert ln["entity_id"] in entities and ln["bu_id"] in bus and ln["cost_center_id"] in ccs
        assert accounts[ln["account_id"]] == ln["line"] and ln["line"] in PL_LINES
    assert {ln["period"] for ln in approved["lines"]} == {f"2026-{m:02d}" for m in range(1, 13)}
    assert draft["status"] == "draft" and draft["fiscal_year"] == 2027 and draft["targets"]
    for tg in draft["targets"]:
        assert tg["bu_id"] in bus and tg["line"] and isinstance(tg["amount"], float)
    assert {s["bu_id"] for s in draft["submissions"]} == bus
    assert all(s["state"] in STATES for s in draft["submissions"])
    outstanding = [s for s in draft["submissions"] if s["state"] != "submitted" and s["due"] < TODAY]
    assert len(outstanding) >= 2, "the cockpit's 'Submissions outstanding' needs late or missing submissions"

    for cx in plan["capex_plan"]:
        assert cx["entity_id"] in entities and cx["period"] in fwd and cx["amount"] > 0 and cx["project"]
    assert [p["name"] for p in plan["scenario_presets"]] == ["Base", "Upside", "Downside"]
    for pr in plan["scenario_presets"]:
        for dl in pr["deltas"]:
            assert dl["period_from"] in fwd and dl["reason"]
            assert (dl["entity_id"] in entities or dl["entity_id"] is None)
            assert sum(k in dl for k in ("new_value", "pct_change", "abs_change")) == 1
    for el in plan["eliminations"]:
        assert el["asset_account_id"] in accounts and el["liability_account_id"] in accounts


@pytest.mark.parametrize("tenant", TENANTS)
def test_people_roles_scopes_and_projects(tenant):
    plan = json.loads((DATA / "fixtures" / f"plan_{tenant}.json").read_text())
    domain = {"cedarline_group": "@cedarline.example", "qarnet_energy_group": "@qarnet.example"}[tenant]
    bus = {r["bu_id"] for r in plan["budgets"][1]["submissions"]}
    seen = set()
    for p in plan["people"]:
        assert p["email"].endswith(domain) and p["email"] not in seen and p["name"]
        seen.add(p["email"])
        assert p["roles"] and set(p["roles"]) <= set(gen.ROLES), p["roles"]
        for s in p["scope"]:
            assert s["kind"] in ("all", "bu") and (s["kind"] == "all" or s["id"] in bus), s
    roles = {r for p in plan["people"] for r in p["roles"]}
    assert {"head_fpa", "cfo", "fpa_analyst", "financial_controller", "budget_owner", "hr_partner", "treasury"} <= roles
    owners = {p["email"] for p in plan["people"]}
    for s in plan["budgets"][1]["submissions"]:
        assert s["owner_email"] in owners
    titles = [p["title"] for p in plan["projects"]]
    if tenant == "cedarline_group":
        assert titles == ["Distribution centre automation", "FY2027 budget", "Q4 rolling forecast", "Distribution driver staffing"]
        dc = plan["projects"][0]
        assert dc["status"] == "blocked" and "benefit evidence" in dc["blocked_reason"].lower()
    else:
        assert len(titles) == 3
    for p in plan["projects"]:
        assert re.fullmatch(r"W0[1-7]", p["template"]) and p["owner_email"] in owners


def test_no_person_in_both_companies():
    plans = [json.loads((DATA / "fixtures" / f"plan_{t}.json").read_text()) for t in TENANTS]
    names = [{p["name"] for p in pl["people"]} for pl in plans]
    emails = [{p["email"] for p in pl["people"]} for pl in plans]
    assert not names[0] & names[1] and not emails[0] & emails[1]


# --------------------------------------------------------------------------------------------- generator, data
def test_generator_is_deterministic(companies):
    again = {c.tenant_id: c for c in gen.build_all()}
    for t in TENANTS:
        assert gen.row_hashes(again[t]) == gen.row_hashes(companies[t]), t
        assert gen.plan_json(again[t]) == gen.plan_json(companies[t]), t


@pytest.mark.parametrize("tenant", TENANTS)
def test_warehouse_reconciles(tenant, companies):
    c = companies[tenant]
    r = gen.checks(c)
    assert r["bs_entity_months"] == len(gen.ACTUAL) * len(c.facts["entities"]) and r["bs_unbalanced"] == 0
    assert r["hc_rollforward_breaks"] == 0 and r["hc_chain_breaks"] == 0
    assert r["personnel_gl_vs_hr_breaks"] == 0
    assert all(n >= 1 for n in r["edge_cases"].values()), r["edge_cases"]
    assert r["budget_codes_overspent"] and r["budget_codes_near_exhausted"]
    assert len(r["position_vs_headcount_mismatch"]) == 1, r["position_vs_headcount_mismatch"]
    pj = r["projection"]
    assert pj["base_breach"] == [] and pj["base_min_cash"] >= pj["floor"]
    assert pj["downside_first_breach"] is not None and pj["downside_min_cash"] < pj["floor"]
    company = c.tables["erp_master.company"].rows[0]
    assert "SYNTHETIC" in company[-1]
    assert all("SYNTHETIC" in tb.comment for tb in c.tables.values())
    periods = {r[0]: r[4] for r in c.tables["erp_master.fiscal_period"].rows}
    assert [p for p, s in periods.items() if s == "C"][-1] == "2026-10" and periods["2026-11"] == "O"
    assert max(r[2] for r in c.tables["erp_gl.journal_line"].rows) == "2026-10"


def test_readme_lists_every_sql_check():
    readme = (DATA / "fixtures" / "README.md").read_text()
    for name, _what, _sql in gen.SQL_CHECKS:
        assert name in readme, name


def test_ff_ff_11_shared_entities_are_declared_and_not_provided_ones_named():
    """Corvane provides the cockpit and the ledger part; the four names both parts define are declared shared, and the
    ledger entities it does not have are declared not provided (FF-FF-11)."""
    import yaml as _yaml
    from pathlib import Path as _Path

    b = _yaml.safe_load((_Path(__file__).parents[1] / "data" / "bindings" / "corvane_energy_group.yaml").read_text())
    assert b["parts"] == ["cockpit", "ledger"]
    assert set(b["shared_entities"]) == {"legal_entity", "gl_account", "budget_code", "fx_rate"}
    assert "pr_line" in b["not_provided"] and "pl_actual" not in b["not_provided"]


def test_ff_ff_11_an_undeclared_overlap_is_still_refused(tmp_path):
    from modules._platform import contract as ct

    class M:
        id = "m"

        def bindings(self):
            return ["t"]

        def parts(self):
            return {"one": {"x": {}}, "two": {"x": {}}}

        def parts_of(self, tenant):
            return ["one", "two"]

        def binding(self, tenant):
            return {"tenant_id": "t"}

        def agents(self):
            return {}

        def processes(self):
            return {}

    import pytest as _pytest

    with _pytest.raises(ct.ContractError, match="both define x"):
        ct.validate(M())
    M.binding = lambda self, tenant: {"tenant_id": "t", "shared_entities": ["x"]}
    ct.validate(M())
