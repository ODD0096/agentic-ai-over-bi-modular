"""Which ready-made visual a chat answer gets from the shape of its rows. No model needed."""

from auto_ontology.server.ecl_dashboard import oiu


def test_two_categories_and_an_amount_become_grouped_bars() -> None:
    rows = [{"product": p, "counterparty": c, "revenue": v}
            for p, cs in {"crude_oil": ["Kestrel", "Falcon", "Ironwood"], "sales_gas": ["Brightwell", "Northwind"]}.items()
            for c, v in zip(cs, [372.4, 261.8, 24.5])]
    rule = oiu._visualization(rows)
    assert "group 'product'" in rule and "label 'counterparty'" in rule


def test_one_category_stays_plain_bars() -> None:
    rule = oiu._visualization([{"region": r, "ecl": v} for r, v in [("SA", 3.0), ("AE", 2.0), ("OM", 1.0)]])
    assert rule.startswith("ECL.ui.bars with label 'region'") and "group" not in rule
