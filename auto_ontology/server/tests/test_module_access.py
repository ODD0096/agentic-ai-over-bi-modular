# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Who may use a module (Admin → Modules → Access; owner, 20 Nov 2026; deny-default since B-04, 26 Nov 2026): the
people and business functions granted it, the CFO and the organisation's administrators; nobody else, also not when
nobody was granted it. A person not given it sees none of its dashboards, gets 403 on its routes and FP&A reads, owns
no step and reads no evidence of its Work processes, and its agents are not called for them (MOD-01…06, 09, 10).
No database: the stored settings are stubbed."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.packs import admin

SETTINGS: dict[str, dict] = {}
FUNCTIONS = {"ana": ["finance"], "bo": ["operations"], "cy": []}
ADMINS = {"root"}
CFOS = {"chief"}
ENABLED = ("budgeting_fpa",)


@pytest.fixture(autouse=True)
def world(monkeypatch: pytest.MonkeyPatch) -> None:
    SETTINGS.clear()
    monkeypatch.setattr(admin, "module_settings", lambda tid: SETTINGS)
    monkeypatch.setattr(
        admin, "person_functions", lambda tid, uid: FUNCTIONS.get(uid, [])
    )
    monkeypatch.setattr(admin, "assignments", lambda tid: {})
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: uid in ADMINS)
    monkeypatch.setattr(admin, "_is_cfo", lambda tid, uid: uid in CFOS)
    monkeypatch.setattr(
        tenancy,
        "all_tenants",
        lambda: [SimpleNamespace(tenant_id="t", modules=ENABLED)],
    )


def test_nobody_granted_means_only_the_cfo_and_administrators() -> None:
    """MOD-01, MOD-03, MOD-04, MOD-10: no grant row (a module just switched on, or never granted) is not open."""
    for uid in ("ana", "bo", "cy"):
        assert not admin.person_has_module("t", uid, "budgeting_fpa")
    assert admin.person_has_module("t", "chief", "budgeting_fpa")  # the CFO, no grant
    assert admin.person_has_module("t", "root", "budgeting_fpa")  # an administrator, no grant
    assert admin.modules_denied("t", "cy") == {"budgeting_fpa"}
    assert admin.modules_denied("t", "chief") == set()
    SETTINGS["budgeting_fpa"] = {"access_people": [], "access_functions": []}
    assert not admin.person_has_module("t", "ana", "budgeting_fpa")


def test_no_person_no_access() -> None:
    """MOD-09: only the server-issued user id counts; without one nothing is granted."""
    SETTINGS["budgeting_fpa"] = {"access_people": ["ana"], "access_functions": ["finance"]}
    assert not admin.person_has_module("t", None, "budgeting_fpa")
    assert not admin.person_has_module("t", "", "budgeting_fpa")
    assert admin.modules_denied("t", None) == {"budgeting_fpa"}


def test_a_granted_module_follows_people_and_functions() -> None:
    """MOD-02, MOD-06: a grant by name or by business function gives the same access; a revoked grant is gone at the
    next check (MOD-05)."""
    SETTINGS["budgeting_fpa"] = {
        "access_people": ["bo"],
        "access_functions": ["finance"],
    }
    assert admin.person_has_module("t", "ana", "budgeting_fpa")  # by function
    assert admin.person_has_module("t", "bo", "budgeting_fpa")  # by name
    assert not admin.person_has_module("t", "cy", "budgeting_fpa")
    assert admin.person_has_module("t", "root", "budgeting_fpa")
    assert admin.modules_denied("t", "cy") == {"budgeting_fpa"}
    assert admin.modules_denied("t", "ana") == set()
    SETTINGS["budgeting_fpa"] = {"access_people": [], "access_functions": ["finance"]}
    assert not admin.person_has_module("t", "bo", "budgeting_fpa")  # revoked


def test_a_broken_grant_read_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(tid: str) -> dict:
        raise RuntimeError("db down")

    monkeypatch.setattr(admin, "module_settings", boom)
    assert not admin.person_has_module("t", "ana", "budgeting_fpa")
    assert admin.person_has_module("t", "chief", "budgeting_fpa")


def test_sees_hides_a_limited_modules_dashboards() -> None:
    SETTINGS["budgeting_fpa"] = {"access_people": [], "access_functions": ["finance"]}
    t = SimpleNamespace(tenant_id="t")
    assert admin.sees(t, "ana", "exec", "budgeting_fpa", cache={})
    assert not admin.sees(t, "cy", "exec", "budgeting_fpa", cache={})
    # a dashboard of another module nobody was granted is hidden too (deny-default), not for an administrator
    assert not admin.sees(t, "ana", "x", "credit_risk", cache={})
    assert admin.sees(t, "root", "x", "credit_risk", cache={})


def test_require_module_refuses_a_person_not_given_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    SETTINGS["budgeting_fpa"] = {"access_people": ["ana"], "access_functions": None}
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: uid in ADMINS)
    tenant = SimpleNamespace(tenant_id="t", has_module=lambda m: True)
    monkeypatch.setattr(tenancy, "require", lambda request: tenant)
    monkeypatch.setattr(tenancy, "record_denial", lambda *a, **k: None)

    def req(uid: str) -> SimpleNamespace:
        return SimpleNamespace(headers={tenancy.USER_HEADER: uid})

    assert tenancy.require_module(req("ana"), "budgeting_fpa") is tenant
    with pytest.raises(HTTPException) as e:
        tenancy.require_module(req("bo"), "budgeting_fpa")
    assert e.value.status_code == 403


def test_fpa_reads_and_work_steps_need_the_grant(monkeypatch: pytest.MonkeyPatch) -> None:
    """The FP&A scope gate (every /fpa read, Brain facts, the planning engine) and the Work guards check the grant
    before the data scope; the CFO still needs a data scope (no bypass, MOD-12)."""
    from auto_ontology.server.fpa import scope as sc
    from auto_ontology.server.work import scope_guard

    SETTINGS["budgeting_fpa"] = {"access_people": ["ana"], "access_functions": []}
    tenant = SimpleNamespace(tenant_id="t", has_module=lambda m: True)
    monkeypatch.setattr(sc, "tenant_of", lambda tid: tenant)
    monkeypatch.setattr(tenancy, "record_denial", lambda *a, **k: None)
    monkeypatch.setattr(
        sc, "of", lambda tid, uid: SimpleNamespace(perms={"fpa:read"}, empty=uid == "chief")
    )
    with pytest.raises(HTTPException) as e:
        sc.require("t", "bo")
    assert e.value.status_code == 403 and "not given you access" in e.value.detail["message"]
    assert sc.require("t", "ana")
    with pytest.raises(HTTPException) as e:  # the CFO passes the grant, not the data scope
        sc.require("t", "chief")
    assert "data scope" in e.value.detail["message"]

    monkeypatch.setattr(scope_guard, "_applies", lambda tid, m: False)
    proc = {"id": "pc-1", "module_id": "budgeting_fpa"}
    assert scope_guard.check("t", proc, {}, "bo") == "this person has no access to the module"
    assert scope_guard.viewer("t", proc, "bo") == "this person has no access to the module"
    assert scope_guard.check("t", proc, {}, "ana") is None
    assert scope_guard.viewer("t", {"id": "pc-2", "module_id": None}, "bo") is None


def test_the_saved_order_reorders_only_that_modules_dashboards() -> None:
    from auto_ontology.server.packs import dashboards as D

    dashes = [
        {"id": "a", "module": "m"},
        {"id": "x", "module": "o"},
        {"id": "b", "module": "m"},
        {"id": "c", "module": "m"},
    ]
    out = D.apply_order(dashes, {"m": {"dashboard_order": ["c", "a"]}})
    assert [d["id"] for d in out] == ["c", "x", "a", "b"]
    assert D.apply_order(dashes, {}) == dashes
