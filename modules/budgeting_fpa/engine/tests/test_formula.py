"""Formula language (spec L3): DAG, cycles with path, references, units, currencies, and no code execution."""

from __future__ import annotations

import ast
import pathlib

import pytest

from modules.budgeting_fpa.engine import formula
from modules.budgeting_fpa.engine.formula import FormulaError, compile_model, evaluate, parse, parse_unit

BASE = {
    "volume": {"unit": "units"},
    "price": {"unit": "EUR/unit"},
    "cogs_pct": {"unit": "%"},
    "dso": {"unit": "days"},
    "days_in_month": {"unit": "days"},
}


def _model(**extra: dict) -> formula.CompiledModel:
    return compile_model({**BASE, **extra})


INPUTS = {"volume": [100.0, 120.0, 0.0, 150.0], "price": [10.0, 10.0, 11.0, 11.0],
          "cogs_pct": [60.0, 60.0, 55.0, 55.0], "dso": [45.0, 45.0, 50.0, 50.0],
          "days_in_month": [30.0, 31.0, 31.0, 28.0]}


def test_compiles_to_a_dag_and_evaluates_per_period() -> None:
    model = _model(
        revenue={"formula": "volume * price", "unit": "EUR"},
        cogs={"formula": "revenue * cogs_pct / 100", "unit": "EUR"},
        gross_profit={"formula": "revenue - cogs", "unit": "EUR"},
        ar={"formula": "revenue * dso / days_in_month", "unit": "EUR"},
        prior_revenue={"formula": "lag(revenue, 1)", "unit": "EUR"},
        next_revenue={"formula": "lead(revenue, 1)", "unit": "EUR"},
        revenue_3m={"formula": "rolling_sum(revenue, 3)", "unit": "EUR"},
        growth_pct={"formula": "if(prior_revenue > 0, (revenue - prior_revenue) / prior_revenue * 100, 0)",
                    "unit": "%"},
        price_per_dso={"formula": "price / dso", "unit": "EUR/unit/day"},
        floor_gp={"formula": "max(gross_profit, 0) + min(abs(-cogs), 1000000)", "unit": "EUR"},
    )
    order = model.order
    assert order.index("revenue") < order.index("cogs") < order.index("gross_profit")
    assert order.index("prior_revenue") < order.index("growth_pct")
    assert set(model.inputs) == set(BASE)
    out = evaluate(model, INPUTS)
    v = out.values
    assert v["revenue"] == [1000.0, 1200.0, 0.0, 1650.0]
    assert v["cogs"] == pytest.approx([600.0, 720.0, 0.0, 907.5])
    assert v["ar"][1] == pytest.approx(1200.0 * 45 / 31)
    assert v["prior_revenue"] == [None, 1000.0, 1200.0, 0.0]
    assert v["next_revenue"] == [1200.0, 0.0, 1650.0, None]
    assert v["revenue_3m"] == [None, None, 2200.0, 2850.0]
    assert v["growth_pct"] == [None, pytest.approx(20.0), pytest.approx(-100.0), 0.0]
    assert v["floor_gp"][0] == pytest.approx(400.0 + 600.0)
    # unavailable values are listed, never silently zero
    assert {"measure": "prior_revenue", "period_index": 0} in out.unavailable
    assert {"measure": "next_revenue", "period_index": 3} in out.unavailable


def test_division_by_zero_is_unavailable() -> None:
    model = _model(revenue={"formula": "volume * price", "unit": "EUR"},
                   unit_price={"formula": "revenue / volume", "unit": "EUR/unit"})
    out = evaluate(model, INPUTS)
    assert out.values["unit_price"][2] is None
    assert {"measure": "unit_price", "period_index": 2} in out.unavailable


def test_cycle_is_rejected_with_its_path() -> None:
    with pytest.raises(FormulaError) as err:
        compile_model({"a": {"formula": "b + 1", "unit": "EUR"}, "b": {"formula": "c * 2", "unit": "EUR"},
                       "c": {"formula": "a", "unit": "EUR"}, "d": {"formula": "a", "unit": "EUR"}})
    assert err.value.code == "CYCLE"
    assert err.value.path == ["a", "b", "c", "a"]
    assert "a -> b -> c -> a" in str(err.value)
    with pytest.raises(FormulaError) as self_ref:
        compile_model({"balance": {"formula": "lag(balance, 1) + 1", "unit": "EUR"}})
    assert self_ref.value.path == ["balance", "balance"]


def test_unknown_reference_and_function() -> None:
    with pytest.raises(FormulaError) as err:
        _model(revenue={"formula": "volume * prise", "unit": "EUR"})
    assert err.value.code == "UNKNOWN_REF" and "prise" in str(err.value) and err.value.measure == "revenue"
    with pytest.raises(FormulaError) as fn:
        _model(revenue={"formula": "sqrt(volume)", "unit": "EUR"})
    assert fn.value.code == "UNKNOWN_FUNCTION"


def test_units_are_checked() -> None:
    with pytest.raises(FormulaError) as add:
        _model(bad={"formula": "volume + price", "unit": "EUR"})
    assert add.value.code == "UNIT"
    with pytest.raises(FormulaError, match="declared"):
        _model(revenue={"formula": "volume * price * dso", "unit": "EUR"})
    with pytest.raises(FormulaError, match="if"):
        _model(x={"formula": "if(volume, price, price)", "unit": "EUR/unit"})
    with pytest.raises(FormulaError, match="same unit"):
        _model(x={"formula": "if(volume > price, volume, price)", "unit": "units"})
    with pytest.raises(FormulaError, match="condition"):
        _model(x={"formula": "(volume > 1) * price", "unit": "EUR/unit"})
    # a bare number takes the unit of the other side; percentages are dimensionless
    model = _model(revenue={"formula": "volume * price + 100", "unit": "EUR"},
                   margin_ok={"formula": "if(cogs_pct < 70, 1, 0)", "unit": "1"})
    assert evaluate(model, INPUTS).values["revenue"][0] == 1100.0
    assert parse_unit("EUR/unit") == (("EUR", 1), ("unit", -1))
    assert parse_unit("units") == (("unit", 1),) and parse_unit("%") == ()


def test_currencies_are_never_mixed() -> None:
    measures = {"sales_eur": {"unit": "EUR"}, "sales_aed": {"unit": "AED"}, "fx": {"unit": "AED/EUR"}}
    with pytest.raises(FormulaError) as add:
        compile_model({**measures, "total": {"formula": "sales_eur + sales_aed", "unit": "EUR"}})
    assert add.value.code == "CURRENCY_MIX"
    with pytest.raises(FormulaError) as cmp_err:
        compile_model({**measures, "big": {"formula": "if(sales_eur > sales_aed, 1, 0)", "unit": "1"}})
    assert cmp_err.value.code == "CURRENCY_MIX"
    with pytest.raises(FormulaError) as declared:
        compile_model({**measures, "total": {"formula": "sales_eur * fx", "unit": "EUR"}})
    assert declared.value.code == "CURRENCY_MIX"
    # an explicit FX conversion composes: EUR x AED/EUR = AED
    ok = compile_model({**measures, "total_aed": {"formula": "sales_eur * fx + sales_aed", "unit": "AED"}})
    out = evaluate(ok, {"sales_eur": [100.0], "sales_aed": [50.0], "fx": [4.0]})
    assert out.values["total_aed"] == [450.0]


@pytest.mark.parametrize("text", [
    "__import__('os')",
    "().__class__",
    "().__class__.__bases__[0].__subclasses__()",
    "volume.__class__",
    "open('/etc/passwd')",
    "eval('1')",
    "exec('import os')",
    "lambda: 1",
    "volume[0]",
    "'text'",
    "volume; import os",
    "volume if price else dso",
    "volume ** 2",
    "@volume",
    "1e5",
    "volume price",
    "min()",
    "lag(volume, price)",
    "lag(volume, 1.5)",
    "if(volume > 1 > 0, 1, 2)",
    "",
])
def test_injection_and_malformed_text_is_refused_by_the_parser(text: str) -> None:
    with pytest.raises(FormulaError):
        parse(text)


def test_the_parser_never_executes_code() -> None:
    source = pathlib.Path(formula.__file__).read_text()
    tree = ast.parse(source)
    called = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert not called & {"eval", "exec", "compile", "__import__"}
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                for alias in node.names} | {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert "ast" not in imported and "builtins" not in imported
    assert "literal_eval" not in source


def test_limits_and_inputs() -> None:
    with pytest.raises(FormulaError, match="nested"):
        parse("(" * 100 + "1" + ")" * 100)
    with pytest.raises(FormulaError, match="longer"):
        parse("1+" * 1500 + "1")
    model = _model(revenue={"formula": "volume * price", "unit": "EUR"})
    with pytest.raises(FormulaError, match="missing input"):
        evaluate(model, {"volume": [1.0]})
    with pytest.raises(FormulaError, match="same number"):
        evaluate(model, {**INPUTS, "volume": [1.0]})
    with pytest.raises(FormulaError, match="finite"):
        evaluate(model, {**INPUTS, "price": [float("nan")] * 4})
    with pytest.raises(FormulaError, match="formula"):
        evaluate(model, {**INPUTS, "revenue": [1.0] * 4})
    with pytest.raises(FormulaError, match="no unit"):
        compile_model({"x": {"formula": None}})
