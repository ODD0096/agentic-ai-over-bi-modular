"""Admin → Agents → Sidekick: settings per organisation, validated, all or nothing, audited (ADR-21 §9)."""

from __future__ import annotations

import uuid

import pytest

from auto_ontology.harness.sidekick import settings as sk


@pytest.fixture
def tenant(pg_dsn: str) -> str:  # noqa: ARG001 — needs the platform database
    tid = f"test_sidekick_{uuid.uuid4().hex[:8]}"
    yield tid
    with sk._conn() as c:  # noqa: SLF001
        c.execute("DELETE FROM sidekick_setting WHERE tenant_id=%s", (tid,))
        c.execute("DELETE FROM org_admin_audit WHERE tenant_id=%s", (tid,))


def test_defaults_until_an_admin_changes_them(tenant: str) -> None:
    assert sk.values(tenant)["sidekick.enabled"] is False  # off until an organisation switches it on
    after = sk.change(tenant, "admin-1", {"sidekick.enabled": True, "interview.max_questions": 3}, "pilot for finance")
    assert after["sidekick.enabled"] is True and after["interview.max_questions"] == 3
    with sk._conn() as c:  # noqa: SLF001
        row = c.execute("SELECT actor, action, reason FROM org_admin_audit WHERE tenant_id=%s", (tenant,)).fetchone()
    assert (row["actor"], row["action"], row["reason"]) == ("admin-1", "sidekick_settings_changed", "pilot for finance")


@pytest.mark.parametrize(
    "changes",
    [{"interview.max_questions": 99}, {"sidekick.effort": "max"}, {"no.such": 1}, {"sidekick.enabled": "yes"}],
)
def test_invalid_changes_store_nothing(tenant: str, changes: dict) -> None:
    with pytest.raises(sk.SettingError):
        sk.change(tenant, "admin-1", {"sidekick.max_steps": 5, **changes}, "a bad change")
    assert sk.values(tenant)["sidekick.max_steps"] == 12  # all or nothing


def test_every_tool_of_adr_21_has_its_admin_settings() -> None:
    keys = {s.key for s in sk.CATALOGUE}
    for must in ("sidekick.enabled", "interview.enabled", "interview.max_questions", "web.enabled", "memory.learn",
                 "tasks.enabled", "projects.enabled", "dashboards.enabled", "docs_out.enabled", "forecast.official_only",
                 "scenario.save_drafts", "verify.allow_unverified"):
        assert must in keys
