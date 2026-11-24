# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""FF-V-00 (ROADMAP.md M0): the plan adapter's P0 findings on the real FP&A store and warehouse.

The ``fpa`` fixture (``conftest.py``) is the module's own integration set-up: the FP&A store and Work tables in a
throw-away database ``work_test_<hex>``, the loaded Cedarline demo warehouse read through the module's binding, the
plans, settings and people seeded from ``data/fixtures/plan_cedarline_group.json``. The goldens here are invariants
(a released plan keeps its input; a BU-only reader gets no group figure; a missing source row is named), so they do
not depend on Cedarline's amounts. The release runs through W02's G4 gate callback (``controls.on_passed``), not
through a full gate review. What a test changes in the session's store (a settings version, plan statuses, a
workspace row) is put back afterwards. Skipped without PostgreSQL or without the Cedarline warehouse (BLOCKED).
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from typing import Any

import pytest

from auto_ontology.server.fpa import (
    controls,
    data,
    model,
    overview,
    scope as sc,
    seed,
    settings,
    store,
)
from modules.budgeting_fpa.engine import statements as S

REPRODUCED = (
    AssertionError,
    pytest.fail.Exception,
)  # a finding fails on its assertion; any other error is not an xfail

WS, PROC = "ws-ffv00-w02", "proc-ffv00-w02"
# without PostgreSQL the ``fpa`` fixture cannot be built: skip, so a set-up error is never counted as an xfail
pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"),
    reason="needs PostgreSQL (FF-V-00 database cases)",
)


@pytest.fixture
def released(fpa) -> Iterator[dict[str, Any]]:
    """The working forecast released through W02's G4 callback; the store is put back afterwards."""
    t = fpa["tenant"]
    plans_before = store.q(
        "SELECT id, status, version FROM fpa_plan WHERE tenant_id=%s AND kind='forecast'",
        (t,),
    )
    settings_before = settings.current(t)
    marker = store.q(
        "SELECT coalesce(max(id), 0) AS id FROM work_event WHERE tenant_id=%s",
        (t,),
        one=True,
    )["id"]
    store.q(
        "INSERT INTO fpa_workspace (tenant_id, id, template_key, process_id, title, artifact, created_by) "
        "VALUES (%s,%s,'W02',%s,'FF-V-00 release',%s,%s) ON CONFLICT DO NOTHING",
        (
            t,
            WS,
            PROC,
            store.j({"kind": "forecast", "ref": seed.FORECAST_PLAN}),
            fpa["head"],
        ),
    )
    with store.tx() as cur:
        controls.on_passed(cur, t, {"id": PROC}, "G4", None, fpa["head"])
    model.clear()
    try:
        yield {"tenant": t, "event_marker": marker, "settings": settings_before}
    finally:
        for p in plans_before:
            store.q(
                "UPDATE fpa_plan SET status=%s, version=%s WHERE tenant_id=%s AND id=%s",
                (p["status"], p["version"], t, p["id"]),
            )
        store.q("DELETE FROM fpa_workspace WHERE tenant_id=%s AND id=%s", (t, WS))
        now = settings.current(t)
        if now["version"] != settings_before["version"]:
            settings.save(
                t,
                "admin_c",
                settings_before["settings"],
                "FF-V-00 test: settings put back",
                now["version"],
            )
        model.clear()


@pytest.mark.xfail(
    raises=REPRODUCED,
    strict=True,
    reason="TS-P0-04 OPEN: a released forecast is rebuilt from current settings",
)
def test_ts_p0_04_released_forecast_keeps_its_input_on_the_real_store(released):
    t = released["tenant"]
    plan = store.q(
        "SELECT status FROM fpa_plan WHERE tenant_id=%s AND id=%s",
        (t, seed.FORECAST_PLAN),
        one=True,
    )
    assert plan["status"] == "published"  # precondition: the release ran
    first = model.build_input(t, seed.FORECAST_PLAN)
    model.clear()
    assert S.input_hash(model.build_input(t, seed.FORECAST_PLAN)) == S.input_hash(
        first
    )  # control: nothing else moves
    cur = settings.current(t)
    new = {
        **cur["settings"],
        "treasury": {
            **cur["settings"]["treasury"],
            "tax_rate_pct": (cur["settings"]["treasury"]["tax_rate_pct"] or 0) + 5,
        },
    }
    settings.save(
        t, "admin_c", new, "FF-V-00: a policy change after the release", cur["version"]
    )
    model.clear()
    again = model.build_input(t, seed.FORECAST_PLAN)
    assert again.policies.tax_rate == first.policies.tax_rate, (
        f"the released outlook now reads tax rate {again.policies.tax_rate} instead of {first.policies.tax_rate}"
    )
    assert S.input_hash(again) == S.input_hash(first)


@pytest.mark.xfail(
    raises=REPRODUCED,
    strict=True,
    reason="TS-P0-01 OPEN: the overview planning tile shows group KPIs to a BU-only reader",
)
def test_ts_p0_01_bu_only_reader_gets_no_group_plan_figure_on_the_real_store(fpa):
    t = fpa["tenant"]
    s = sc.of(
        t, "u-jonas-peeters"
    )  # budget owner of Retail: one business unit (test_sec01)
    assert not s.all and s.bus == {"u-ret"}
    pid = model.working_plan_id(t)
    group = model.kpis(
        model.run(t, pid)[1]
    )  # the group figures a full-scope reader is entitled to
    tile = overview._planning(t, s)
    leaked = [
        (m["label"], m["value"])
        for m in tile.get("metrics", [])
        if m["value"] is not None
        and any(
            abs(float(m["value"]) - g) < 1.0
            for g in (group["revenue_fy"], group["ebitda_fy"])
        )
    ]
    assert not leaked, f"group plan figures shown to a Retail-only reader: {leaked}"


@pytest.mark.xfail(
    raises=REPRODUCED,
    strict=True,
    reason="TS-P0-02 OPEN: missing opening balance-sheet rows are loaded as 0.0",
)
def test_ts_p0_02_missing_opening_rows_are_named_on_the_real_store(fpa, monkeypatch):
    """The real warehouse read, with one entity's AR and AP rows at the cutoff left out (as a mapping gap would)."""
    t = fpa["tenant"]
    real = data.read
    cut = data.cutoff(t)
    entity = next(
        r["entity_id"]
        for r in real(t, "bs_balance")
        if r["period"] == cut and r["line"] == "ar" and float(r["balance"]) != 0
    )

    def read(tenant_id: str, name: str, *a: Any, **k: Any) -> list[dict[str, Any]]:
        rows = real(tenant_id, name, *a, **k)
        if name == "bs_balance":
            rows = [
                r
                for r in rows
                if not (
                    r["entity_id"] == entity
                    and r["period"] == cut
                    and r["line"] in ("ar", "ap")
                )
            ]
        return rows

    monkeypatch.setattr(data, "read", read)
    model.clear()
    try:
        inp = model.build_input(t, seed.FORECAST_PLAN)
    except (
        S.EngineInputError,
        data.NeedsSetup,
    ) as exc:  # the golden: refused, naming the entity and the lines
        msg = str(exc)
        named = set(re.findall(r"\b(ar|ap)\b", msg))
        assert entity in msg and named == {"ar", "ap"}, msg
        return
    opening = inp.entity(entity).opening
    assert "ar" not in opening and "ap" not in opening, {
        k: opening.get(k) for k in ("ar", "ap")
    }


def test_g10_the_w02_release_records_who_released_which_plan(released, fpa):
    """The release audit trail on the real store: the G4 callback writes a NEW fpa_outlook_released event."""
    t = released["tenant"]
    ev = store.q(
        "SELECT * FROM work_event WHERE tenant_id=%s AND event_type='fpa_outlook_released' AND id > %s "
        "ORDER BY id DESC LIMIT 1",
        (t, released["event_marker"]),
        one=True,
    )
    assert (
        ev
        and ev["actor_id"] == fpa["head"]
        and seed.FORECAST_PLAN in str(ev["payload"])
    ), ev
