# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Who may use a module (Admin → Modules → Access; owner, 20 Nov 2026): the whole organisation unless limited to
named people or business functions; an administrator always; a person not given it sees none of its dashboards and
gets 403 on its routes. No database: the stored settings are stubbed."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.packs import admin

SETTINGS: dict[str, dict] = {}
FUNCTIONS = {"ana": ["finance"], "bo": ["operations"], "cy": []}
ADMINS = {"root"}


@pytest.fixture(autouse=True)
def world(monkeypatch: pytest.MonkeyPatch) -> None:
    SETTINGS.clear()
    monkeypatch.setattr(admin, "module_settings", lambda tid: SETTINGS)
    monkeypatch.setattr(
        admin, "person_functions", lambda tid, uid: FUNCTIONS.get(uid, [])
    )
    monkeypatch.setattr(admin, "assignments", lambda tid: {})
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, tid: uid in ADMINS)


def test_an_open_module_is_everyones() -> None:
    for uid in ("ana", "bo", "cy", "root"):
        assert admin.person_has_module("t", uid, "budgeting_fpa")
    assert admin.modules_denied("t", "cy") == set()


def test_a_limited_module_follows_people_and_functions() -> None:
    SETTINGS["budgeting_fpa"] = {
        "access_people": ["bo"],
        "access_functions": ["finance"],
    }
    assert admin.person_has_module("t", "ana", "budgeting_fpa")  # by function
    assert admin.person_has_module("t", "bo", "budgeting_fpa")  # by name
    assert not admin.person_has_module("t", "cy", "budgeting_fpa")
    assert admin.person_has_module(
        "t", "root", "budgeting_fpa"
    )  # an administrator always
    assert admin.modules_denied("t", "cy") == {"budgeting_fpa"}
    assert admin.modules_denied("t", "ana") == set()


def test_sees_hides_a_limited_modules_dashboards() -> None:
    SETTINGS["budgeting_fpa"] = {"access_people": [], "access_functions": ["finance"]}
    t = SimpleNamespace(tenant_id="t")
    assert admin.sees(t, "ana", "exec", "budgeting_fpa", cache={})
    assert not admin.sees(t, "cy", "exec", "budgeting_fpa", cache={})
    # a dashboard of another, open module is unaffected
    assert admin.sees(t, "cy", "x", "credit_risk", cache={})


def test_require_module_refuses_a_person_not_given_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    SETTINGS["budgeting_fpa"] = {"access_people": ["ana"], "access_functions": None}
    tenant = SimpleNamespace(tenant_id="t", has_module=lambda m: True)
    monkeypatch.setattr(tenancy, "require", lambda request: tenant)
    monkeypatch.setattr(tenancy, "record_denial", lambda *a, **k: None)

    def req(uid: str) -> SimpleNamespace:
        return SimpleNamespace(headers={tenancy.USER_HEADER: uid})

    assert tenancy.require_module(req("ana"), "budgeting_fpa") is tenant
    with pytest.raises(HTTPException) as e:
        tenancy.require_module(req("bo"), "budgeting_fpa")
    assert e.value.status_code == 403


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
