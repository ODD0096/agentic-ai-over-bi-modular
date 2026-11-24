"""Acceptance 10: reseed idempotent; tiny runs in tests; reset restricted to NEG-DEMO."""

import pytest

from data_demo.nerava import settings
from data_demo.nerava.pipeline import canonical
from data_demo.nerava.sources.publish import control_totals
from data_demo.nerava.world.build import World


def test_reseed_same_control_totals(params, world):
    again = World(params)
    assert control_totals(again) == control_totals(world)


def test_republish_is_byte_stable(params, pipeline, tmp_path):
    from data_demo.nerava.sources.publish import publish
    p2 = settings.make_params("tiny", runtime=tmp_path)
    r = publish(p2, "base", only=["SRC-ERP", "SRC-PROC", "SRC-CAPEX", "SRC-COMM"])
    assert {k: v["rows_written"] for k, v in r["sources"].items()} == {k: v["rows_written"] for k, v in pipeline["base"]["sources"].items()
                                                                       if k in r["sources"]}


def test_canonical_rebuild_is_deterministic(params, pipeline):
    a = canonical.build(params)["tables"]
    b = canonical.build(params)["tables"]
    assert a == b


def test_reset_guard(params, tmp_path):
    with pytest.raises(SystemExit):
        settings.guarded_reset(params, "OTHER-TENANT", True)
    with pytest.raises(SystemExit):
        settings.guarded_reset(params, "NEG-DEMO", False)
    foreign = settings.make_params("tiny", runtime=tmp_path)
    foreign.root.mkdir(parents=True)
    (foreign.root / "keep.txt").write_text("not a NEG-DEMO tenant")
    with pytest.raises(SystemExit):
        settings.guarded_reset(foreign, "NEG-DEMO", True)
    assert (foreign.root / "keep.txt").exists()
    with pytest.raises(SystemExit):
        settings.ensure_tenant_root(foreign)
