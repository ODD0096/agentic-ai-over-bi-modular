"""Admin → Modules thresholds (audit AD5): a module manifest's settings are percentages (5 = 5 %), a SQL pack's
thresholds are shares (0.08 = 8 %); each carries its unit and bounds to the screen, and a save outside the bounds is
refused (422) instead of stored."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi import HTTPException

from auto_ontology.server.packs import admin

ROOT = Path(__file__).resolve().parents[3]


def _fpa_manifest() -> dict:
    return yaml.safe_load((ROOT / "modules" / "budgeting_fpa" / "module.yaml").read_text())


def test_manifest_settings_are_percent_with_their_bounds() -> None:
    meta = admin.settings_meta({}, _fpa_manifest())
    assert meta["materiality_pct"] == {"unit": "percent", "label": "Materiality (% of budget)", "min": 0.0, "max": 100.0}
    assert meta["near_exhausted_pct"]["unit"] == "percent"
    assert (meta["near_exhausted_pct"]["min"], meta["near_exhausted_pct"]["max"]) == (50.0, 100.0)


def test_pack_thresholds_are_shares_between_0_and_1() -> None:
    meta = admin.settings_meta({"thresholds": {"stage3_critical": 0.08}}, None)
    assert meta == {"stage3_critical": {"unit": "share", "label": None, "min": 0.0, "max": 1.0}}


def test_percent_values_are_kept_as_percent() -> None:
    meta = admin.settings_meta({}, _fpa_manifest())
    assert admin.check_settings({"materiality_pct": 5, "near_exhausted_pct": 90, "unknown": 3}, meta) == {
        "materiality_pct": 5.0, "near_exhausted_pct": 90.0}


@pytest.mark.parametrize("values", [{"materiality_pct": 500}, {"near_exhausted_pct": 9000}, {"materiality_pct": -1},
                                    {"near_exhausted_pct": 40}, {"materiality_pct": float("nan")},
                                    {"materiality_pct": "five"}])
def test_out_of_range_percent_is_refused(values: dict) -> None:
    with pytest.raises(HTTPException) as e:
        admin.check_settings(values, admin.settings_meta({}, _fpa_manifest()))
    assert e.value.status_code == 422


def test_share_above_one_is_refused() -> None:
    meta = admin.settings_meta({"thresholds": {"growth_weak": 0.25}}, None)
    assert admin.check_settings({"growth_weak": 0.3}, meta) == {"growth_weak": 0.3}
    with pytest.raises(HTTPException) as e:
        admin.check_settings({"growth_weak": 25}, meta)
    assert e.value.status_code == 422
    assert "0 % and 100 %" in e.value.detail


def test_an_amount_setting_is_kept_as_an_amount() -> None:
    """VE-P1-03 (FF-V-05): the absolute materiality is an amount in USD m, not a percentage; bounds in its own unit."""
    meta = admin.settings_meta({}, _fpa_manifest())
    assert meta["materiality_abs_usd_m"] == {"unit": "amount", "label": "Materiality (USD m)", "min": 0.0, "max": 1000.0}
    assert admin.check_settings({"materiality_abs_usd_m": 7.5}, meta) == {"materiality_abs_usd_m": 7.5}
    with pytest.raises(HTTPException) as e:
        admin.check_settings({"materiality_abs_usd_m": 2000}, meta)
    assert e.value.status_code == 422 and "between 0 and 1000." in e.value.detail
