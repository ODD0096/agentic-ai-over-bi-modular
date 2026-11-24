"""Admin → Daily data feed: only an administrator of the caller's organisation sees or starts that organisation's
feed (``packs.admin._admin``: ``tenancy.require`` then ``tenancy.is_org_admin``); the routes take no organisation
from the request, so no other organisation's feed can be named."""

from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server import data_feed, tenancy

OWN = SimpleNamespace(tenant_id="corvane_energy_group")


class Req:
    def __init__(self, uid: str) -> None:
        self.headers = {tenancy.USER_HEADER: uid}


@pytest.fixture
def org(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {"viewed": [], "started": []}
    monkeypatch.setattr(tenancy, "require", lambda request: OWN)
    monkeypatch.setattr(
        tenancy,
        "is_org_admin",
        lambda uid, tid: uid == "u-admin" and tid == OWN.tenant_id,
    )
    monkeypatch.setattr(
        data_feed,
        "view",
        lambda t: seen["viewed"].append(t.tenant_id) or {"tenant": t.tenant_id},
    )
    monkeypatch.setattr(data_feed.pipeline, "is_running", lambda tid: False)

    class Thread:
        def __init__(self, target: Any, args: tuple[Any, ...], **_: Any) -> None:
            self.args = args

        def start(self) -> None:
            seen["started"].append(self.args[0].tenant_id)

    monkeypatch.setattr(data_feed.threading, "Thread", Thread)
    return seen


def test_a_member_who_is_not_an_administrator_is_refused(org: dict[str, Any]) -> None:
    for handler in (data_feed.get_view, data_feed.run_now):
        with pytest.raises(HTTPException) as e:
            asyncio.run(handler(Req("u-member")))  # type: ignore[arg-type]
        assert e.value.status_code == 403
    assert org == {"viewed": [], "started": []}


def test_an_administrator_sees_and_starts_only_their_own_organisation(
    org: dict[str, Any],
) -> None:
    assert asyncio.run(data_feed.get_view(Req("u-admin"))) == {"tenant": OWN.tenant_id}  # type: ignore[arg-type]
    asyncio.run(data_feed.run_now(Req("u-admin")))  # type: ignore[arg-type]
    assert org == {"viewed": [OWN.tenant_id], "started": [OWN.tenant_id]}


def test_the_routes_take_no_organisation_from_the_request() -> None:
    for handler in (data_feed.get_view, data_feed.run_now):
        assert list(inspect.signature(handler).parameters) == ["request"]
