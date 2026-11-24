"""The shared figure check (auto_ontology/server/grounding.py): wrong sign, unit, scale or digits never pass; the
forms the app itself displays do. No database and no model are needed."""

from __future__ import annotations

import pytest

from auto_ontology.server.grounding import Evidence, grounded, ungrounded
from auto_ontology.server.packs import deck as DK

EV = "Revenue rose 10.3% to $12.35M; margin 4.2%; 1,234,567 accounts."


# ------------------------------------------------------------------------------------- the four wrong examples


@pytest.mark.parametrize("text", [
    "Revenue fell 10.3%.",              # direction wrong
    "Margin was $4.2M.",                # unit wrong
    "Revenue was $12.35B.",             # scale wrong
    "Accounts 1,234,999.",              # digits wrong
])
def test_wrong_figures_are_rejected(text: str) -> None:
    assert ungrounded(text, EV), text


def test_direction_is_named_as_such() -> None:
    assert ungrounded("Revenue fell 10.3%.", EV) == ["10.3% (wrong direction)"]
    assert ungrounded("Revenue decreased by 10.3%.", EV) == ["10.3% (wrong direction)"]
    assert ungrounded("A 10.3% decline in revenue.", EV) == ["10.3% (wrong direction)"]
    assert ungrounded("Revenue rose 10.3% to $12.35M.", EV) == []
    assert ungrounded("Revenue grew 10.3%.", EV) == []


def test_level_after_a_direction_word_is_not_a_change() -> None:
    assert ungrounded("Revenue fell to $12.35M.", EV) == []  # "fell to" names a level


def test_direction_unknown_in_evidence_does_not_fail() -> None:
    assert ungrounded("Margin fell 4.2%.", EV) == []  # the evidence gives 4.2% no direction
    assert ungrounded("Margin rose 4.2%.", EV) == []


# ------------------------------------------------------------------------------------- correct forms pass


def test_rounding_to_fewer_digits_passes_and_more_digits_does_not() -> None:
    assert ungrounded("Revenue reached $12.4M, about $12M.", EV) == []
    assert ungrounded("Revenue was 12.35 million.", EV) == []
    assert ungrounded("Revenue was 12,350,000 USD.", EV) == []  # the same value written in full
    assert ungrounded("Revenue was $12.351M.", EV) == ["$12.351M"]
    assert ungrounded("Revenue was $12.36M.", EV) == ["$12.36M"]
    assert ungrounded("Margin about 4%.", EV) == []
    assert ungrounded("Margin 5%.", EV) == ["5%"]


def test_percent_and_points_do_not_stand_for_each_other() -> None:
    ev = "Uptime 92.4% (previous period 91.6%, 0.8 pp higher)."
    assert ungrounded("Uptime rose 0.8 pp to 92.4%.", ev) == []
    assert ungrounded("Uptime rose +0.8 pp.", ev) == []
    assert ungrounded("Uptime rose 0.8% to 92.4%.", ev) == ["0.8%"]
    assert ungrounded("Uptime fell 0.8 pp.", ev) == ["0.8 pp (wrong direction)"]
    assert ungrounded("Uptime rose 0.8 percentage points.", ev) == []


def test_display_formats_of_the_app_pass() -> None:
    rows = [(13_412_345, "money"), (1_234_567, "number"), (0.042, "pct"), (-0.024, "pct"), (-2_100_000, "money"),
            (950.5, "money"), (3.14159, "number2"), (12_500.0, "number1")]
    shown = [DK.fmt(v, f) for v, f in rows]
    ev = "Figures: " + "; ".join(shown) + ". Coverage ×3.1. Change " + DK.signed(800_000, "money") + "."
    text = ("Sales reached $13.4M (13.4 million), 1,234,567 units, a 4.2% margin; price fell −2.4%; cash −$2.1M; "
            "fee $950.50; ratio 3.14; volume 12,500.0; coverage ×3.1 or 3.1x; change +$800.0K.")
    assert ungrounded(text, ev) == [], (ev, ungrounded(text, ev))


def test_signed_evidence_figures() -> None:
    ev = "Price: 2.1 (previous period 2.15, down 2.4%). Cash −$2.1M."
    assert ungrounded("Price fell 2.4%.", ev) == []
    assert ungrounded("Price −2.4%.", ev) == []
    assert ungrounded("Price rose 2.4%.", ev) == ["2.4% (wrong direction)"]
    assert ungrounded("Price +2.4%.", ev) == ["+2.4% (wrong direction)"]
    assert ungrounded("Cash of $2.1M.", ev) == []


# ------------------------------------------------------------------------------------- number words


@pytest.mark.parametrize("text", ["Revenue doubled.", "Accounts tripled.", "Margin halved.",
                                  "Margin rose twelve percent.", "A dozen sites failed.", "Three sites failed.",
                                  "Revenue grew twice as fast."])
def test_number_words_are_rejected_without_their_equivalent(text: str) -> None:
    assert ungrounded(text, EV), text


def test_number_words_with_their_equivalent_pass() -> None:
    assert ungrounded("Revenue doubled.", "Revenue rose 100.0% to $2.0M.") == []
    assert ungrounded("Revenue doubled.", "Revenue ×2.0 on last year.") == []
    assert ungrounded("Revenue doubled.", "Revenue fell 100.0%.") == ["doubled (wrong direction)"]
    assert ungrounded("Margin rose twelve percent.", "Margin up 12.0%.") == []
    assert ungrounded("Three sites failed.", "Sites failing: 3.") == []
    assert ungrounded("Three sites failed.", "Three sites failed the audit.") == []
    assert ungrounded("One of the sites failed.", EV) == []  # a word, not a quantity
    assert ungrounded("Revenue was 13.4 million.", "Revenue $13.4M.") == []


# ------------------------------------------------------------------------------------- dates, periods, identifiers


def test_dates_and_periods_need_the_same_date_in_the_evidence() -> None:
    ev = "This analysis compares 1 Jul 2026 – 30 Sep 2026 with 1 Apr 2026 – 30 Jun 2026. FY2027 plan; Q4 2026 close."
    assert ungrounded("In Q4 and FY2027, since 30 Sep 2026 and in Jul 2026; 2026 overall.", ev) == []
    assert ungrounded("The FY2028 plan.", ev) == ["FY2028"]
    assert ungrounded("By Q3.", ev) == ["Q3"]
    assert ungrounded("In 2025.", ev) == ["2025"]
    assert ungrounded("On 15 Aug 2026.", ev) == ["15 Aug 2026"]
    assert ungrounded("Sales by month: Sep 26.", ev) == []
    assert ungrounded("Since 2026-09-30.", ev) == []


def test_digits_inside_evidence_dates_or_calc_do_not_ground_figures() -> None:
    ev = "This analysis compares 1 Jul 2026 – 30 Sep 2026."
    assert ungrounded("30 sites failed.", ev) == ["30"]
    assert ungrounded("Revenue $2,026.", ev) == ["$2,026"]


def test_glued_tokens_are_checked() -> None:
    assert ungrounded("Scale x1000.", EV) == ["x1000"]
    assert ungrounded("The A320 fleet; account SGB-104.", "Fleet A320; account SGB-104.") == []
    assert ungrounded("Account SGB-105.", "Account SGB-104.") == ["SGB-105"]
    assert ungrounded("A 12-month horizon.", EV) == ["12-month"]
    assert ungrounded("A 12-month horizon.", EV, labels=["12-month"]) == []
    assert ungrounded("Stage 2 grew.", EV, labels=["stage 2"]) == []


def test_small_integers_are_no_longer_free() -> None:
    assert ungrounded("3 sites failed.", EV) == ["3"]
    assert ungrounded("All 3 sites failed.", Evidence(EV, counts=[3])) == []
    assert ungrounded("01 Revenue. 02 Margin.", EV) == []  # zero-padded list markers


def test_deck_grounded_uses_the_shared_check() -> None:
    facts = ["Revenue rose 10.3% to $12.35M", "Margin 4.2%"]
    assert DK.grounded("Revenue up 10.3% to $12.4M", facts)
    assert not DK.grounded("Revenue fell 10.3%", facts)
    assert not DK.grounded("Margin $4.2M", facts)
    assert not DK.grounded("Revenue $12.35B", facts)
    assert not DK.grounded("Two fields failed", facts)  # small numbers are no longer free
    assert grounded("Revenue $12.35M", "\n".join(facts))


def test_structured_values_ground_rounded_text() -> None:
    ev = Evidence("Table, amounts in USD").add_value(304_612_345.0, "USD").add_value(-0.0412 * 100, "%", -1)
    assert ungrounded("ECL $304.6M, down 4.1%.", ev) == []
    assert ungrounded("ECL 304.6M.", ev) == []
    assert ungrounded("ECL AED 304.6M.", ev) == ["AED 304.6M"]
    assert ungrounded("ECL rose 4.1%.", ev) == ["4.1% (wrong direction)"]


def test_ecl_formats_and_stage_names() -> None:
    from auto_ontology.server.ecl_dashboard import insights as E

    ev = ("Portfolio ECL: $304.61M, up 4.1% on the baseline. Drivers: UAE +$1.20M (55.0% of the net change); "
          "KSA −$0.45M (-20.6% of the net change). Stage 2 share 13.5% (previous 13.9%).")
    ok = ("ECL rose 4.1% to $304.6M; UAE added $1.20M, 55.0% of the net change, while KSA fell $0.45M. "
          "Stage 2 share fell to 13.5% from 13.9%; check Stages 1, 2 and 3 and the 12-month PD.")
    assert E.ungrounded(ok, ev) == []
    assert E.ungrounded("ECL fell 4.1%.", ev) == ["4.1% (wrong direction)"]
    assert E.ungrounded("UAE added $1.20B.", ev) == ["$1.20B"]


def test_arabic_text_with_western_digits() -> None:
    assert ungrounded("ارتفعت الإيرادات بنسبة 10.3% إلى $12.35M.", EV) == []
    assert ungrounded("ارتفعت الإيرادات بنسبة 11.3% إلى $12.35M.", EV) == ["11.3%"]


def test_synth_evidence_carries_the_strict_check() -> None:
    from auto_ontology.server.ecl_dashboard import synth

    money = synth.Money(None)
    a = synth.shape({"question": "ECL by country", "text": "", "columns": ["country", "ecl", "ecl_change"],
                     "rows": [{"country": "UAE", "ecl": 304612345.0, "ecl_change": -1200000.0}]}, money, None)
    text, allowed = synth.evidence([a], "", money)
    assert synth.ungrounded("UAE ECL was $304.6M, down $1.2M.", allowed) == []
    assert synth.ungrounded("UAE ECL was $304.6B.", allowed) == ["$304.6B"]
    assert synth.ungrounded("UAE ECL rose $1.2M.", allowed) == ["$1.2M (wrong direction)"]
    assert "304.6" in allowed  # the legacy strings stay for agent_tasks' e-mail check
