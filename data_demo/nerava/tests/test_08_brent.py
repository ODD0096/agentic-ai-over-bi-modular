"""Acceptance 8: three distinct deck inputs give different results via a repeatable script."""

from data_demo.nerava.analytics import scenario


def test_three_decks_give_ordered_results(con):
    s1 = scenario.run(con)
    s2 = scenario.run(con)
    assert s1 == s2  # repeatable
    res = {x["scenario_id"]: x for x in s1["results"]}
    low, base, high = res["SCN-2027-LOW"], res["SCN-2027-BASE"], res["SCN-2027-HIGH"]
    assert (low["brent_usd_bbl"], base["brent_usd_bbl"], high["brent_usd_bbl"]) == (65.0, 80.0, 90.0)
    for k in ("oil_revenue_usd", "ebitda_usd", "ocf_usd", "fcf_usd", "headroom_usd"):
        assert low[k] < base[k] < high[k], k
    assert low["capex_deferral_usd"] > 0 and base["capex_deferral_usd"] == 0
    assert low["closing_net_debt_usd"] > base["closing_net_debt_usd"] > high["closing_net_debt_usd"]
    assert s1["base_reproduces_plan_oil_revenue"]
