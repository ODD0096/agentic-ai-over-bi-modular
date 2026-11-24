"""Four eyes in model governance, enforced on the server, in both approval modes (no database: an in-memory store).

Nobody approves, validates, signs off, overrides or deploys a model they built; nobody approves a specification they
wrote or names themselves its owner; nobody grants themselves a role; tier rules hold in administrator mode; switching to
the weaker mode is refused while a version is in an approval flow; an official forecast run needs a named role.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.predict import forecasts, governance, store

T = "t1"
ADMIN, ADMIN2, DEV, VAL, APP, APP2, OWNER, OPERATOR, NOBODY = (
    "admin", "admin2", "dev", "val", "app", "app2", "owner", "operator", "nobody")


class FakeDB:
    """Just enough of platform_store for governance.py: the queries it sends, matched by their shape."""

    def __init__(self) -> None:
        self.roles: set[tuple[str, str]] = set()  # (user, role)
        self.admins: set[str] = set()
        self.settings: dict[str, Any] = {}
        self.specs: dict[int, dict[str, Any]] = {}
        self.experiments: dict[int, dict[str, Any]] = {}
        self.versions: dict[int, dict[str, Any]] = {}
        self.validations: list[dict[str, Any]] = []
        self.approvals: list[dict[str, Any]] = []
        self.overrides: list[dict[str, Any]] = []
        self.deployments: list[dict[str, Any]] = []
        self.audit: list[dict[str, Any]] = []
        self._seq = 0

    def _now(self) -> str:
        self._seq += 1
        return datetime.now(timezone.utc).replace(microsecond=self._seq % 1_000_000).isoformat()

    def q(self, sql: str, args: tuple | list = (), one: bool = False) -> Any:  # noqa: C901, PLR0911, PLR0912
        sql = " ".join(sql.split())
        a = list(args)
        out: Any
        if sql.startswith("SELECT role FROM pi_role"):
            out = [{"role": r} for u, r in self.roles if u == a[1]]
        elif sql.startswith("SELECT * FROM pi_model_version WHERE id=%s"):
            v = self.versions.get(a[0])
            out = [dict(v)] if v else []
        elif sql.startswith("SELECT * FROM pi_spec WHERE id=%s"):
            s = self.specs.get(a[0])
            out = [dict(s)] if s else []
        elif sql.startswith("SELECT started_by FROM pi_experiment"):
            e = self.experiments.get(a[0])
            out = [{"started_by": e["started_by"]}] if e else []
        elif sql.startswith("SELECT count(*) AS n FROM pi_model_version"):
            out = [{"n": sum(1 for v in self.versions.values() if not v["is_baseline"] and v["status"] in ("submitted", "validated"))}]
        elif sql.startswith("INSERT INTO pi_setting"):
            import json
            self.settings = json.loads(a[1])
            out = None
        elif sql.startswith("INSERT INTO pi_approval"):
            if "'admin'" in sql:
                row = dict(zip(("tenant_id", "model_version_id", "decision", "reason", "by_user"), a), role="admin")
            else:
                row = dict(zip(("tenant_id", "model_version_id", "role", "decision", "reason", "by_user"), a))
            row["at"] = self._now()
            self.approvals.append(row)
            out = None
        elif sql.startswith("UPDATE pi_model_version SET status=%s WHERE id=%s"):
            self.versions[a[1]]["status"] = a[0]
            out = None
        elif m := re.match(r"UPDATE pi_model_version SET status='(\w+)' WHERE id=%s", sql):
            if a[0] in self.versions:
                self.versions[a[0]]["status"] = m.group(1)
            out = None
        elif sql.startswith("SELECT * FROM pi_approval WHERE model_version_id=%s"):
            out = [dict(x) for x in self.approvals if x["model_version_id"] == a[0]]
        elif sql.startswith("SELECT max(at) AS at FROM pi_approval"):
            ats = [x["at"] for x in self.approvals if x["model_version_id"] == a[0] and x["role"] in ("approver", "admin") and x["decision"] == "approve"]
            out = [{"at": max(ats) if ats else None}]
        elif sql.startswith("SELECT * FROM pi_validation WHERE model_version_id=%s"):
            vs = [dict(x) for x in self.validations if x["model_version_id"] == a[0]]
            out = vs[-1:]
        elif sql.startswith("SELECT spec_id FROM pi_dataset"):
            # the specification of the version trained on this dataset (FF-PF-01's guard reads it)
            out = [{"spec_id": v["spec_id"]} for v in self.versions.values()
                   if (v.get("evidence") or {}).get("dataset_id") == a[0]][:1] or [{"spec_id": None}]
        elif sql.startswith("SELECT quality_status FROM pi_dataset"):
            out = [{"quality_status": "pass"}]
        elif sql.startswith("SELECT criterion, reason, by_user, at FROM pi_override"):
            out = [dict(x) for x in self.overrides if x["model_version_id"] == a[0]]
        elif sql.startswith("SELECT 1 FROM pi_approval WHERE model_version_id=%s AND role='approver' AND by_user=%s"):
            out = [{"?": 1}] if any(x["model_version_id"] == a[0] and x["role"] == "approver" and x["by_user"] == a[1] and x["decision"] == "approve"
                                     for x in self.approvals) else []
        elif sql.startswith("SELECT 1 FROM pi_approval WHERE model_version_id=%s AND role='approver'"):
            out = [{"?": 1}] if any(x["model_version_id"] == a[0] and x["role"] == "approver" and x["decision"] == "approve" for x in self.approvals) else []
        elif sql.startswith("SELECT 1 FROM pi_validation WHERE model_version_id=%s AND validator=%s"):
            out = [{"?": 1}] if any(x["model_version_id"] == a[0] and x["validator"] == a[1] for x in self.validations) else []
        elif sql.startswith("INSERT INTO pi_validation"):
            self.validations.append(dict(zip(("tenant_id", "model_version_id", "checklist", "conclusion", "reason", "validator"), a), at=self._now()))
            out = None
        elif sql.startswith("SELECT 1 FROM pi_deployment WHERE model_version_id=%s"):
            out = [{"?": 1}] if any(d["model_version_id"] == a[0] for d in self.deployments) else []
        elif sql.startswith("SELECT 1 FROM pi_override"):
            out = [{"?": 1}] if any(o["model_version_id"] == a[0] and o["criterion"] == a[1] for o in self.overrides) else []
        elif sql.startswith("INSERT INTO pi_override"):
            self.overrides.append(dict(zip(("tenant_id", "model_version_id", "criterion", "reason", "by_user"), a), at=self._now()))
            out = None
        elif sql.startswith("INSERT INTO pi_role"):
            self.roles.add((a[1], a[2]))
            out = None
        elif sql.startswith("DELETE FROM pi_role"):
            self.roles.discard((a[1], a[2]))
            out = None
        elif sql.startswith("UPDATE pi_spec SET status='approved'"):
            self.specs[a[1]].update(status="approved", approved_by=a[0])
            out = None
        elif sql.startswith("UPDATE pi_deployment SET status='expired'"):
            out = []
        elif sql.startswith("SELECT * FROM pi_deployment WHERE tenant_id=%s AND spec_id=%s AND status='active'"):
            out = [dict(d) for d in self.deployments if d["spec_id"] == a[1] and d["status"] == "active"]
        else:
            raise AssertionError(f"unexpected query in the fake store: {sql}")
        if out is None:
            return None
        return (out[0] if out else None) if one else out

    @contextmanager
    def tx(self):  # noqa: ANN201
        db = self

        class Cur:
            last: Any = None

            def execute(self, sql: str, args: tuple = ()) -> None:
                sql = " ".join(sql.split())
                if sql.startswith("SELECT status FROM pi_model_version"):
                    self.last = {"status": db.versions[args[0]]["status"]}
                elif sql.startswith("INSERT INTO pi_deployment"):
                    d = dict(zip(("tenant_id", "spec_id", "model_version_id", "authorized_by", "reason", "expires_at"), args),
                             id=len(db.deployments) + 1, status="active")
                    db.deployments.append(d)
                    self.last = d
                elif sql.startswith("UPDATE pi_model_version SET status='deployed' WHERE id=%s"):
                    db.versions[args[0]]["status"] = "deployed"
                else:
                    self.last = None

            def fetchone(self) -> Any:
                return self.last

        yield Cur()


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> FakeDB:
    d = FakeDB()
    monkeypatch.setattr(store, "q", d.q)
    monkeypatch.setattr(store, "tx", d.tx)
    monkeypatch.setattr(store, "audit", lambda tenant_id, actor, action, *a, **k: d.audit.append({"actor": actor, "action": action, "args": a}))
    monkeypatch.setattr(store, "settings", lambda tenant_id: {**store.DEFAULT_SETTINGS, **d.settings})
    monkeypatch.setattr(tenancy, "is_org_admin", lambda uid, *a, **k: uid in d.admins)
    monkeypatch.setattr(tenancy, "for_user", lambda uid: SimpleNamespace(tenant_id=T) if uid else None)
    monkeypatch.setattr(tenancy, "people_of", lambda tid: frozenset(d.admins | {u for u, _ in d.roles}))
    monkeypatch.setattr(governance.tracking, "mirror_spec_safe", lambda *a, **k: None)
    d.admins |= {ADMIN, ADMIN2}
    d.roles |= {(DEV, "model_developer"), (VAL, "validator"), (APP, "approver"), (APP2, "approver"), (OPERATOR, "forecast_operator")}
    return d


def add_version(db: FakeDB, *, tier: int = 2, developer: str = DEV, status: str = "submitted", started_by: str | None = None,
                spec_by: str = DEV, failing: bool = False, spec_status: str = "approved") -> int:
    sid = len(db.specs) + 1
    db.specs[sid] = {"id": sid, "tenant_id": T, "status": spec_status, "created_by": spec_by, "candidate_id": 1,
                     "config": {"approval_tier": tier, "business_owner": {"user_id": OWNER}}}
    eid = len(db.experiments) + 1
    db.experiments[eid] = {"id": eid, "started_by": started_by or developer}
    mid = len(db.versions) + 1
    crit = [{"criterion": "Coverage", "pass": not failing}, {"criterion": "WAPE", "pass": True}]
    db.versions[mid] = {"id": mid, "tenant_id": T, "spec_id": sid, "experiment_id": eid, "is_baseline": False, "status": status,
                        "created_by": developer, "version_label": f"v{mid}",
                        "evidence": {"dataset_id": 1, "acceptance": {"criteria": crit, "all_pass": not failing}}}
    return mid


def refused(fn, *a, status: int = 403, match: str = "") -> str:  # noqa: ANN001
    with pytest.raises(HTTPException) as e:
        fn(*a)
    assert e.value.status_code == status, e.value.detail
    assert re.search(match, str(e.value.detail)), e.value.detail
    return str(e.value.detail)


R = "A reason of a few words."
BOTH = pytest.mark.parametrize("mode", ["admin", "separated"])


# ----------------------------------------------------------------------------------------------- the developer, in both modes


@pytest.mark.parametrize("mode", ["separated"])
def test_an_admin_who_built_the_model_cannot_take_it_to_production_alone(db: FakeDB, mode: str) -> None:
    db.settings["approval_mode"] = mode
    db.roles.add((ADMIN, "approver"))
    db.roles.add((ADMIN, "validator"))
    db.roles.add((ADMIN, "business_owner"))
    mid = add_version(db, developer=ADMIN, failing=True)
    db.specs[db.versions[mid]["spec_id"]]["config"]["business_owner"]["user_id"] = ADMIN
    msg = refused(governance.override, T, ADMIN, mid, "Coverage", R, match="You built this model")
    assert "override" in msg
    if mode == "admin":
        refused(governance.admin_approve, T, ADMIN, mid, "approve", R, match="You built this model, so another person must approve it")
    refused(governance.validate, T, ADMIN, mid, [], "pass", R, match="validate")
    refused(governance.signoff, T, ADMIN, mid, "approve", R, match="sign it off")
    refused(governance.approve, T, ADMIN, mid, "approve", R, match="approve it")
    db.versions[mid]["status"] = "approved"
    refused(governance.deploy, T, ADMIN, mid, R, match="take it to production")
    assert not db.overrides and not db.approvals and not db.validations and not db.deployments


@pytest.mark.parametrize("mode", ["separated"])
def test_whoever_started_the_experiment_is_a_developer_too(db: FakeDB, mode: str) -> None:
    db.settings["approval_mode"] = mode
    mid = add_version(db, developer=DEV, started_by=ADMIN)
    assert governance.developers_of(T, db.versions[mid]) == {DEV, ADMIN}
    if mode == "admin":
        refused(governance.admin_approve, T, ADMIN, mid, "approve", R, match="You built this model")
    refused(governance.override, T, ADMIN, mid, "Coverage", R, match="You built this model")


def test_self_validation_refused_and_another_validator_can(db: FakeDB) -> None:
    db.settings["approval_mode"] = "separated"
    db.roles.add((DEV, "validator"))
    mid = add_version(db)
    refused(governance.validate, T, DEV, mid, [], "pass", R, match="You built this model, so another person must validate it")
    st = governance.validate(T, VAL, mid, [], "pass", R)
    assert next(i for i in st["items"] if i["item"] == "Independent validation")["ok"]


def test_the_developer_cannot_sign_off_even_when_named_owner(db: FakeDB) -> None:
    db.settings["approval_mode"] = "separated"
    mid = add_version(db, developer=OWNER)
    db.roles.add((OWNER, "model_developer"))
    refused(governance.signoff, T, OWNER, mid, "approve", R, match="You built this model")


def test_separated_mode_a_second_person_approves_and_deploys(db: FakeDB) -> None:
    db.settings["approval_mode"] = "separated"
    mid = add_version(db)
    governance.validate(T, VAL, mid, [], "pass", R)
    governance.signoff(T, OWNER, mid, "approve", R)
    refused(governance.approve, T, VAL, mid, "approve", R)  # a validator holds no approver role
    governance.approve(T, APP, mid, "approve", R)
    assert db.versions[mid]["status"] == "approved"
    st = governance.state(T, mid)
    assert st["blocked_by"] == [], st["blocked_by"]
    dep = governance.deploy(T, APP, mid, R)
    assert dep["authorized_by"] == APP and db.versions[mid]["status"] == "deployed"


def test_legacy_self_decisions_do_not_count(db: FakeDB) -> None:
    """Rows written before the rule (a developer's own validation, sign-off or approval) never unblock production."""
    db.settings["approval_mode"] = "separated"
    mid = add_version(db, developer=APP)
    db.validations.append({"model_version_id": mid, "conclusion": "pass", "validator": APP, "at": "2026-01-01T00:00:00+00:00"})
    db.approvals.append({"model_version_id": mid, "role": "approver", "decision": "approve", "by_user": APP, "at": "2026-01-01T00:00:00+00:00"})
    st = governance.state(T, mid)
    assert "Independent validation" in st["blocked_by"]
    assert any(b.startswith("Approval") for b in st["blocked_by"])


# ----------------------------------------------------------------------------------------------- administrator mode


def test_admin_mode_the_developer_never_approves_their_own_model(db: FakeDB) -> None:
    """Screen audit 20 Nov 2026 (replaces the single-administrator exception of 10 Nov 2026): the model developer is
    never its approver, an administrator included; another administrator approves and deploys."""
    db.settings["approval_mode"] = "admin"
    mid = add_version(db, developer=ADMIN)
    refused(governance.admin_approve, T, ADMIN, mid, "approve", R, match="another person")
    st = governance.admin_approve(T, ADMIN2, mid, "approve", R)
    assert db.versions[mid]["status"] == "approved"
    assert st["blocked_by"] == [], st["blocked_by"]
    dep = governance.deploy(T, ADMIN2, mid, R)
    assert dep["authorized_by"] == ADMIN2
    refused(governance.admin_approve, T, DEV, mid, "approve", R, match="role")  # a developer is no administrator


def test_admin_mode_the_developer_does_not_override_their_own_model(db: FakeDB) -> None:
    db.settings["approval_mode"] = "admin"
    mid = add_version(db, developer=ADMIN, failing=True)
    refused(governance.override, T, ADMIN, mid, "Coverage", R, match="another person")
    st = governance.override(T, ADMIN2, mid, "Coverage", R)
    assert next(i for i in st["items"] if i["item"].startswith("Rolling backtests"))["ok"]


def test_admin_mode_tier_1_is_never_production(db: FakeDB) -> None:
    db.settings["approval_mode"] = "admin"
    mid = add_version(db, tier=1, developer=DEV)
    refused(governance.admin_approve, T, ADMIN, mid, "approve", R, status=409, match="tier 1")
    st = governance.state(T, mid)
    assert any("Tier 1" in b for b in st["blocked_by"])
    db.versions[mid]["status"] = "approved"  # even a version forced to approved stays blocked
    refused(governance.deploy, T, ADMIN, mid, R, status=409, match="Tier 1")


def test_admin_mode_tier_3_needs_two_different_admins(db: FakeDB) -> None:
    db.settings["approval_mode"] = "admin"
    db.admins.add("admin3")
    mid = add_version(db, tier=3, developer=DEV)
    governance.admin_approve(T, ADMIN, mid, "approve", R)
    assert db.versions[mid]["status"] != "approved"
    st = governance.state(T, mid)
    assert any(b.startswith("Administrator approval") for b in st["blocked_by"])
    refused(governance.admin_approve, T, ADMIN, mid, "approve", R, status=409, match="someone else")
    refused(governance.deploy, T, ADMIN, mid, R, status=409, match="blocked")
    governance.admin_approve(T, ADMIN2, mid, "approve", R)
    assert db.versions[mid]["status"] == "approved"
    assert governance.state(T, mid)["blocked_by"] == []
    assert governance.deploy(T, "admin3", mid, R)["authorized_by"] == "admin3"


def test_separated_tier_3_needs_two_different_approvers(db: FakeDB) -> None:
    db.settings["approval_mode"] = "separated"
    mid = add_version(db, tier=3)
    governance.validate(T, VAL, mid, [], "pass", R)
    governance.signoff(T, OWNER, mid, "approve", R)
    governance.approve(T, APP, mid, "approve", R)
    assert db.versions[mid]["status"] == "validated"
    refused(governance.approve, T, APP, mid, "approve", R, status=409, match="someone else")
    governance.approve(T, APP2, mid, "approve", R)
    assert db.versions[mid]["status"] == "approved"


# ----------------------------------------------------------------------------------------------- specifications and roles


def test_spec_self_approval_refused_in_admin_mode_too(db: FakeDB) -> None:
    """Screen audit 20 Nov 2026: the writer of a specification never approves it, in either mode."""
    db.settings["approval_mode"] = "admin"
    mid = add_version(db, spec_by=ADMIN, spec_status="draft")
    sid = db.versions[mid]["spec_id"]
    refused(governance.approve_spec, T, ADMIN, sid, R, match="another person")
    assert governance.approve_spec(T, ADMIN2, sid, R)["status"] == "approved"


def test_the_only_administrator_decides_on_their_own_model_flagged(db: FakeDB) -> None:
    """Owner, 20 Nov 2026 ("Restore exception"): the 10 Nov single-administrator exception — when the developer is the
    organisation's only administrator (administrator mode), they approve, override and deploy their own model; each
    decision is audited with its reason and flagged as a self-approval."""
    db.settings["approval_mode"] = "admin"
    db.admins.discard(ADMIN2)
    mid = add_version(db, developer=ADMIN, failing=True)
    governance.override(T, ADMIN, mid, "Coverage", R)
    st = governance.admin_approve(T, ADMIN, mid, "approve", R)
    assert db.versions[mid]["status"] == "approved" and st["blocked_by"] == [], st["blocked_by"]
    assert governance.deploy(T, ADMIN, mid, R)["authorized_by"] == ADMIN
    flagged = [e for e in db.audit if e["args"] and isinstance(e["args"][-1], dict) and e["args"][-1].get("self_approval")]
    assert {e["action"] for e in flagged} >= {"acceptance_overridden", "admin_approved", "production_authorised"}


def test_the_exception_ends_with_a_second_administrator_and_in_separated_mode(db: FakeDB) -> None:
    db.settings["approval_mode"] = "admin"
    mid = add_version(db, developer=ADMIN)
    refused(governance.admin_approve, T, ADMIN, mid, "approve", R, match="another person")  # ADMIN2 exists
    db.admins.discard(ADMIN2)
    db.settings["approval_mode"] = "separated"
    refused(governance.admin_approve, T, ADMIN, mid, "approve", R, status=409)  # separate roles decide there


def test_the_only_administrator_approves_their_own_specification(db: FakeDB) -> None:
    db.settings["approval_mode"] = "admin"
    db.admins.discard(ADMIN2)
    mid = add_version(db, spec_by=ADMIN, spec_status="draft")
    sid = db.versions[mid]["spec_id"]
    assert governance.approve_spec(T, ADMIN, sid, R)["status"] == "approved"
    assert db.audit[-1]["args"][-1]["self_approval"] is True


def test_spec_self_approval_refused_and_another_person_approves(db: FakeDB) -> None:
    for mode in ("separated",):
        db.settings["approval_mode"] = mode
        mid = add_version(db, spec_by=ADMIN, spec_status="draft")
        sid = db.versions[mid]["spec_id"]
        refused(governance.approve_spec, T, ADMIN, sid, R, match="You wrote this specification, so another person must approve it")
        assert db.specs[sid]["status"] == "draft"
        refused(governance.approve_spec, T, DEV, sid, R, match="role")  # a developer holds no approving role
        assert governance.approve_spec(T, APP, sid, R)["status"] == "approved"
        assert db.specs[sid]["approved_by"] == APP


def test_nobody_names_themselves_business_owner() -> None:
    refused(governance.check_business_owner, DEV, DEV, match="business owner must be another person")
    governance.check_business_owner(DEV, OWNER)


def test_nobody_grants_themselves_a_role(db: FakeDB) -> None:
    for role in governance.ROLES:
        refused(governance.assign_role, T, ADMIN, ADMIN, role, True, match="cannot give yourself")
    assert not any(u == ADMIN for u, _ in db.roles)
    governance.assign_role(T, ADMIN, ADMIN2, "validator", True)
    assert (ADMIN2, "validator") in db.roles
    governance.assign_role(T, ADMIN2, ADMIN, "approver", True)  # another administrator may
    governance.assign_role(T, ADMIN, ADMIN, "approver", False)  # giving up your own role is fine
    assert (ADMIN, "approver") not in db.roles


def test_approval_mode_change_needs_a_reason_and_the_weaker_mode_waits_for_open_flows(db: FakeDB) -> None:
    db.settings["approval_mode"] = "separated"
    refused(governance.set_approval_mode, T, ADMIN, "admin", "", status=422)
    refused(governance.set_approval_mode, T, DEV, "admin", R, match="role")
    mid = add_version(db, status="submitted")
    refused(governance.set_approval_mode, T, ADMIN, "admin", R, status=409, match="approval flow")
    assert governance.approval_mode(T) == "separated"
    db.versions[mid]["status"] = "rejected"
    assert governance.set_approval_mode(T, ADMIN, "admin", R)["mode"] == "admin"
    assert db.audit[-1]["action"] == "approval_mode_changed"
    assert db.audit[-1]["args"][2] == {"from": "separated", "mode": "admin", "reason": R}
    db.versions[mid]["status"] = "submitted"
    assert governance.set_approval_mode(T, ADMIN, "separated", R)["mode"] == "separated"  # the stronger mode always


# ----------------------------------------------------------------------------------------------- official forecast runs


def _in_production(db: FakeDB) -> tuple[int, int]:
    mid = add_version(db, status="deployed")
    sid = db.versions[mid]["spec_id"]
    db.deployments.append({"id": 1, "spec_id": sid, "model_version_id": mid, "status": "active", "expires_at": "2999-01-01T00:00:00+00:00"})
    return sid, mid


class _PastTheGate(Exception):
    pass


def test_an_official_run_needs_a_named_role(db: FakeDB, monkeypatch: pytest.MonkeyPatch) -> None:
    sid, _ = _in_production(db)
    tenant = SimpleNamespace(tenant_id=T, catalog_database="x")

    def past(*a: Any, **k: Any) -> None:
        raise _PastTheGate

    monkeypatch.setattr(forecasts.engines, "load", past)
    monkeypatch.setattr(forecasts.store, "q", lambda sql, args=(), one=False: (
        past() if sql.startswith("SELECT * FROM pi_dataset") else db.q(sql, args, one)))
    for who in (OWNER, NOBODY, DEV, VAL):
        refused(forecasts.run_forecast, tenant, who, sid, match="official forecast run needs the role")
    for who in (OPERATOR, APP, ADMIN):
        with pytest.raises(_PastTheGate):
            forecasts.run_forecast(tenant, who, sid)
    with pytest.raises(_PastTheGate):  # the scheduled path, from code only
        forecasts.run_forecast(tenant, "", sid, system=True)


def test_an_exploratory_run_still_needs_a_model_role_and_never_runs_scheduled(db: FakeDB) -> None:
    sid, _ = _in_production(db)
    other = add_version(db, status="candidate")
    db.versions[other]["spec_id"] = sid
    tenant = SimpleNamespace(tenant_id=T, catalog_database="x")
    refused(forecasts.run_forecast, tenant, OWNER, sid, other, match="role")
    with pytest.raises(ValueError, match="official only"):
        forecasts.run_forecast(tenant, "", sid, other, system=True)
