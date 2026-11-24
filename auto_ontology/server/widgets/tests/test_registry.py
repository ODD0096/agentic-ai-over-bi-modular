"""Registry lifecycle on PostgreSQL: idempotency, immutability, validation, publication, four eyes, AI drafts,
races, retire and rollback (WL-T01, T02, T16, T19, T30)."""

from __future__ import annotations

import copy
import os
import threading
import uuid

import psycopg
import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.widgets import instances, registry, store
from auto_ontology.server.widgets.schemas import InstanceIn, WidgetDefinition

from .conftest import ORG_A, ORG_B

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)


def key() -> str:
    return f"k-{uuid.uuid4().hex[:16]}"


def custom_def(
    lid: str = "FIN-90", name: str = "Revenue trend for Upstream"
) -> WidgetDefinition:
    c = copy.deepcopy(registry.content_of(registry.templates()["FIN-02"].definition))
    c["logical_id"], c["display_name"] = lid, name
    return WidgetDefinition.model_validate(c)


def fin02_rev(desc: str) -> WidgetDefinition:
    c = copy.deepcopy(registry.content_of(registry.templates()["FIN-02"].definition))
    c["description"] = desc
    return WidgetDefinition.model_validate(c)


def test_T01_same_logical_id_twice_is_idempotent_or_a_conflict(world):
    k = key()
    a = registry.create_definition(ORG_A, "ana", custom_def(), k)
    b = registry.create_definition(ORG_A, "ana", custom_def(), k)
    assert a["revision"] == b["revision"] == 1 and b.get("idempotent_replay")
    with pytest.raises(HTTPException) as e:
        registry.create_definition(ORG_A, "ana", custom_def(), key())
    assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:  # the same key for another body
        registry.create_definition(
            ORG_A, "ana", custom_def(name="Something else entirely"), k
        )
    assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:  # a shipped id cannot be re-created
        registry.create_definition(ORG_A, "ana", custom_def("FIN-02"), key())
    assert e.value.status_code == 409
    assert (
        store.q(
            "SELECT count(*) AS n FROM widget_definition WHERE tenant_id=%s AND logical_id='FIN-90'",
            (ORG_A,),
            one=True,
        )["n"]
        == 1
    )


def test_revision_content_is_immutable_and_never_deleted(world, widget_db):
    registry.create_definition(ORG_A, "ana", custom_def(), key())
    with psycopg.connect(tenancy._dsn(widget_db), autocommit=True) as c:
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute(
                "UPDATE widget_revision SET content='{}'::jsonb WHERE tenant_id=%s",
                (ORG_A,),
            )
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute("DELETE FROM widget_revision WHERE tenant_id=%s", (ORG_A,))
        with pytest.raises(psycopg.errors.RaiseException):
            c.execute("DELETE FROM widget_audit_event WHERE tenant_id=%s", (ORG_A,))


def _validated_rev2(world, author: str = "ana") -> dict:
    r = registry.create_revision(
        ORG_A, author, "FIN-02", fin02_rev("Monthly trend, revision two."), key()
    )
    assert r["revision"] == 2 and r["status"] == "draft"
    rep = registry.validate(world.tenant(ORG_A), "admin_a", "FIN-02", 2)
    assert rep["ok"], rep
    return r


def test_publish_needs_validation_publisher_reason_hash_and_four_eyes(world):
    r = registry.create_revision(
        ORG_A, "admin_a", "FIN-02", fin02_rev("Monthly trend, revision two."), key()
    )
    with pytest.raises(HTTPException) as e:  # not validated yet
        registry.publish(
            ORG_A, "admin2_a", "FIN-02", 2, r["content_hash"], "Ready for use", key()
        )
    assert e.value.status_code == 409
    registry.validate(world.tenant(ORG_A), "admin_a", "FIN-02", 2)
    with pytest.raises(HTTPException) as e:  # an editor is not a publisher
        registry.publish(
            ORG_A, "ana", "FIN-02", 2, r["content_hash"], "Ready for use", key()
        )
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # four eyes: the author does not publish
        registry.publish(
            ORG_A, "admin_a", "FIN-02", 2, r["content_hash"], "Ready for use", key()
        )
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # the reviewed hash must be the revision's
        registry.publish(
            ORG_A, "admin2_a", "FIN-02", 2, "0" * 64, "Ready for use", key()
        )
    assert e.value.status_code == 409
    out = registry.publish(
        ORG_A, "admin2_a", "FIN-02", 2, r["content_hash"], "Ready for use", key()
    )
    assert out["published_revision"] == 2 and out["previous"] == 1
    st = registry.state(ORG_A, "FIN-02")
    assert (
        registry.revision(st, 1)["status"] == "superseded"
        and registry.revision(st, 2)["status"] == "published"
    )
    # another organisation still sees the shipped revision 1
    assert registry.state(ORG_B, "FIN-02")["published_revision"] == 1
    assert store.verify_chain(ORG_A)["ok"]


def test_T02_pinned_instance_keeps_its_revision_after_a_new_publication(world):
    pinned = instances.create(
        ORG_A,
        "ana",
        InstanceIn(
            logical_id="FIN-02",
            config={"view": "revenue_months"},
            source_policy="pin_versions",
            idempotency_key=key(),
        ),
    )
    live = instances.create(
        ORG_A,
        "ana",
        InstanceIn(
            logical_id="FIN-02",
            config={"view": "revenue_months"},
            idempotency_key=key(),
        ),
    )
    r = _validated_rev2(world)
    registry.publish(
        ORG_A, "admin2_a", "FIN-02", 2, r["content_hash"], "Revision two", key()
    )
    t = world.tenant(ORG_A)
    assert (
        instances.result(t, "ana", pinned["instance_id"]).resolved_definition_revision
        == 1
    )
    res = instances.result(t, "ana", live["instance_id"])
    assert res.resolved_definition_revision == 2
    assert any("published revision 2" in x for x in res.limitations)


def test_T16_ai_draft_is_a_draft_until_a_person_publishes_it(world):
    from auto_ontology.server.widgets import router as _r  # noqa: F401 — the WL-09 route uses these calls

    d = registry.create_definition(
        ORG_A,
        "agent:widget_composer",
        custom_def("AI-90", "Proposed revenue trend"),
        key(),
        actor_type="agent",
        origin="ai_draft",
        on_behalf_of="admin_a",
    )
    assert (
        d["status"] == "draft"
        and d["origin"] == "ai_draft"
        and d["created_by_type"] == "agent"
    )
    lib = registry.library(ORG_A, "ana")
    assert "AI-90" not in {x["logical_id"] for x in lib["definitions"]}, (
        "a draft is not discoverable"
    )
    with pytest.raises(HTTPException) as e:
        registry.publish(
            ORG_A,
            "agent:widget_composer",
            "AI-90",
            1,
            d["content_hash"],
            "auto",
            key(),
            actor_type="agent",
        )
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # not validated
        registry.publish(
            ORG_A, "admin2_a", "AI-90", 1, d["content_hash"], "Reviewed by me", key()
        )
    assert e.value.status_code == 409
    registry.validate(world.tenant(ORG_A), "admin2_a", "AI-90", 1)
    with pytest.raises(
        HTTPException
    ) as e:  # the person it was drafted for does not publish it themselves
        registry.publish(
            ORG_A, "admin_a", "AI-90", 1, d["content_hash"], "Reviewed by me", key()
        )
    assert e.value.status_code == 403
    out = registry.publish(
        ORG_A, "admin2_a", "AI-90", 1, d["content_hash"], "Reviewed and approved", key()
    )
    assert out["published_revision"] == 1


def test_T30_duplicate_click_and_publication_race(world):
    r = _validated_rev2(world)
    k = key()
    a = registry.publish(
        ORG_A, "admin2_a", "FIN-02", 2, r["content_hash"], "Revision two", k
    )
    b = registry.publish(
        ORG_A, "admin2_a", "FIN-02", 2, r["content_hash"], "Revision two", k
    )
    assert b.get("idempotent_replay") and b["event_id"] == a["event_id"]
    # a race of two publishers on the same revision: one pointer move, the other a conflict
    r3 = registry.create_revision(
        ORG_A, "ana", "FIN-02", fin02_rev("Monthly trend, revision three."), key()
    )
    registry.validate(world.tenant(ORG_A), "admin_a", "FIN-02", 3)
    results: list[object] = []

    def go(who: str) -> None:
        try:
            results.append(
                registry.publish(
                    ORG_A, who, "FIN-02", 3, r3["content_hash"], "Revision three", key()
                )
            )
        except HTTPException as exc:
            results.append(exc.status_code)

    ts = [
        threading.Thread(target=go, args=(w,))
        for w in ("admin_a", "admin2_a", "admin2_a")
    ]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sum(1 for x in results if isinstance(x, dict)) == 1
    assert all(x in (409,) for x in results if not isinstance(x, dict))
    ev = store.q(
        "SELECT revision FROM widget_audit_event WHERE tenant_id=%s AND action='published' ORDER BY id",
        (ORG_A,),
    )
    assert [e["revision"] for e in ev] == [2, 3]
    assert registry.state(ORG_A, "FIN-02")["published_revision"] == 3
    assert store.verify_chain(ORG_A)["ok"]


def test_T19_retire_keeps_history_and_rollback_restores(world, widget_db):
    from auto_ontology.server.widgets import placements
    from auto_ontology.server.widgets.schemas import PlacementIn

    from .conftest import dashboard

    inst = instances.create(
        ORG_A,
        "ana",
        InstanceIn(
            logical_id="FIN-03",
            config={},
            source_policy="pin_versions",
            idempotency_key=key(),
        ),
    )
    out = registry.retire(ORG_A, "admin_a", "FIN-03", "Replaced by a new bridge", key())
    assert out["retired"] and out["impact"]["instances"] == 1
    assert "FIN-03" not in {
        x["logical_id"] for x in registry.library(ORG_A, "ana")["definitions"]
    }
    res = instances.result(world.tenant(ORG_A), "ana", inst["instance_id"])
    assert (
        res.resolved_definition_revision == 1
        and res.lifecycle == "retired"
        and res.rows
    )
    d = dashboard(widget_db, ORG_A, "ana")
    with pytest.raises(HTTPException) as e:
        placements.create(
            world.tenant(ORG_A),
            "ana",
            PlacementIn(
                instance_id=inst["instance_id"], host_ref=str(d), idempotency_key=key()
            ),
        )
    assert e.value.status_code == 409
    registry.rollback(ORG_A, "admin2_a", "FIN-03", 1, "Bridge is needed again", key())
    assert "FIN-03" in {
        x["logical_id"] for x in registry.library(ORG_A, "ana")["definitions"]
    }
    actions = [e["action"] for e in registry.audit_trail(ORG_A, "admin_a", "FIN-03")]
    assert actions == ["retired", "rolled_back"]


def test_usage_and_admin_list_are_for_editors(world):
    instances.create(
        ORG_A,
        "ana",
        InstanceIn(
            logical_id="FIN-01", config={"kpi": "revenue_period"}, idempotency_key=key()
        ),
    )
    u = registry.usage(ORG_A, "admin_a", "FIN-01")
    assert (
        u["instances"] == 1
        and {"type": "provider", "ref": "fpa.kpi"} in u["dependencies"]
    )
    with pytest.raises(HTTPException):
        registry.usage(ORG_A, "cora", "FIN-01")
    lst = registry.admin_list(ORG_A, "ana")
    assert {d["logical_id"] for d in lst["definitions"]} >= set(registry.templates())
    assert (
        len(lst["reserved"]) == 10
    )  # RISK-01 left the reserved catalog (spec 01 SIM-G); PLAN-05 is built (Step 07)
    with pytest.raises(HTTPException):
        registry.admin_list(ORG_A, "cora")
