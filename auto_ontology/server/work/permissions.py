"""Who may do what in Work (spec §11; ADR-WORK-007).

Identity is the signed identity and the person's organisation (tenancy). Authority is a fixed map from business role
to permission, read from ``work_role`` (one row per person and role, set by an organisation administrator). Nothing
the browser sends grants a permission: not the login role, not ``chat:use``, not ``x-ecl-admin``.

Every member of an organisation gets :data:`MEMBER`: read and create their own work, comment, ask the agent to
prepare, read processes and evidence they may see. An organisation administrator configures (templates, roles,
policies, the monitor) but decides nothing unless they also hold a business role: designing a process is not
approving inside it (spec §2.2).
"""

from __future__ import annotations

from typing import Any, Iterable

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import store

MEMBER = frozenset({"work:read", "work:create", "work:comment", "work:prepare_agent", "process:read",
                    "evidence:read", "documents:preview", "audit:read", "agent:run", "evidence:link"})
ADMIN = frozenset({"work:admin", "work:assign", "process:configure", "process:publish", "agent:configure",
                   "audit:export", "evidence:validate", "fpa:configure"})
_DECIDER = frozenset({"work:decide", "process:submit", "process:approve", "process:start", "work:delegate"})
_MANAGER = _DECIDER | {"work:assign", "evidence:export"}

# Budgeting & FP&A (spec v2.0 H1-H3, ADR-FPA-011). Reading FP&A data also needs a data scope (fpa_scope): a role
# without a scope row sees nothing. The FP&A Head's four "any" grants make them the module's business super-approver
# inside their organisation; they never lift hard controls, segregation of duties or another organisation's walls.
FPA_READ = frozenset({"fpa:read"})
FPA_HEAD = frozenset({"fpa:read", "fpa:plan:edit", "fpa:plan:approve", "fpa:scenario:preview", "fpa:scenario:save",
                      "fpa:driver:record", "fpa:transfer:request", "fpa:transfer:approve", "fpa:workspace:create",
                      "fpa:variance:explain", "fpa:peer:review", "fpa:peer:publish", "fpa:export",
                      "fpa:gate:approve:any", "fpa:gate:override:business", "fpa:gate:reopen:any",
                      "fpa:release:authorize", "fpa:baseline:prepare", "fpa:baseline:accept",
                      "fpa:target:prepare"})
FPA_ANALYST = frozenset({"fpa:read", "fpa:plan:edit", "fpa:scenario:preview", "fpa:scenario:save", "fpa:driver:record",
                         "fpa:workspace:create", "fpa:variance:explain", "fpa:export", "fpa:baseline:prepare",
                         "fpa:target:prepare"})
# Decision Optimization (spec 02 §13.1, OPT-R09): solving a liquidity decision is its own authority, never the scenario
# preview grant. Lever eligibility (which spend is discretionary or deferrable) is proposed by the business and
# approved by the Financial Controller, never by the proposer; nobody but a person decides on a candidate.
OPT_READ = frozenset({"fpa:optimization:read"})
OPT_ANALYST = OPT_READ | {"fpa:optimization:problem:create", "fpa:optimization:solve", "fpa:optimization:submit",
                          "fpa:optimization:lever:propose"}
OPT_HEAD = OPT_ANALYST | {"fpa:optimization:approve", "fpa:optimization:override:business"}
# Financial Baseline (Step 05 §2.3, §9.2): the analyst (and the Head) prepare a baseline package; the Financial
# Controller certifies its closed actuals (accounting sign-off); the Head of FP&A accepts it for target setting. Three
# distinct people: the server refuses a certifier or acceptor who prepared it. No grant lifts a failed hard control.
# Target Processing (Step 06): the analyst (and the Head) prepare target packages (``fpa:target:prepare``); G1 approval
# is the Work approval of the Head of FP&A (``process:approve`` + the gate), never by whoever prepared or submitted.
# Budget submissions (Step 07 §7.4): distinct grants instead of the generic ``fpa:workspace:create`` (BD-P04): the
# accountable budget owner edits and submits their own unit (``budget:submission:edit/submit``); an independent FP&A
# reviewer accepts or returns (``budget:submission:review``, never on a revision they own or wrote); the Head of FP&A
# decides per-unit exceptions (``budget:exception:decide``, never their own proposal); G2/G3 are Work approvals.
BUDGET_OWNER = frozenset({"budget:submission:edit", "budget:submission:submit", "budget:exception:propose"})
BUDGET_ANALYST = frozenset({"budget:cycle:prepare", "budget:submission:review", "budget:exception:propose",
                            "budget:calculation:run"})
BUDGET_HEAD = frozenset({"budget:cycle:prepare", "budget:exception:propose", "budget:exception:decide",
                         "budget:calculation:run"})

#: business roles an administrator can grant, with what each may do and a line for the Admin screen
ROLES: dict[str, dict[str, Any]] = {
    "cfo": {"label": "CFO", "perms": _MANAGER | OPT_READ | {"audit:export", "fpa:read", "fpa:scenario:preview",
                                                             "fpa:workspace:create", "fpa:export"}},
    "head_fpa": {"label": "Head of FP&A", "perms": _MANAGER | FPA_HEAD | OPT_HEAD | BUDGET_HEAD},
    "fpa_analyst": {"label": "FP&A analyst / lead", "perms": _DECIDER | FPA_ANALYST | OPT_ANALYST | BUDGET_ANALYST},
    "fpa_reviewer": {"label": "FP&A reviewer", "perms": _DECIDER | OPT_READ | {"fpa:read", "fpa:scenario:preview"}},
    "financial_controller": {"label": "Financial controller",
                             "perms": _MANAGER | OPT_READ | {"fpa:read", "fpa:transfer:review", "fpa:variance:explain",
                                                             "fpa:workspace:create", "fpa:export",
                                                             "fpa:optimization:lever:approve",
                                                             "fpa:baseline:certify", "budget:calculation:run"}},
    "budget_owner": {"label": "Budget owner",
                     "perms": _DECIDER | OPT_READ | {"fpa:read", "fpa:plan:edit", "fpa:transfer:request",
                                                     "fpa:variance:explain", "fpa:workspace:create",
                                                     "fpa:optimization:lever:propose"} | BUDGET_OWNER},
    "data_steward": {"label": "Data steward", "perms": _DECIDER | {"fpa:read", "fpa:data:steward"}},
    "hr_partner": {"label": "HR business partner",
                   "perms": _DECIDER | {"fpa:read", "fpa:hr:detail", "fpa:workforce:edit", "fpa:workspace:create"}},
    "treasury": {"label": "Treasury", "perms": _DECIDER | OPT_READ | {"fpa:read", "fpa:scenario:preview",
                                                                        "fpa:driver:record"}},
    "strategy_analyst": {"label": "Strategy / peer analyst",
                         "perms": _DECIDER | {"fpa:read", "fpa:peer:extract", "fpa:peer:review", "fpa:workspace:create"}},
    "project_owner": {"label": "Project owner", "perms": _DECIDER | {"fpa:read", "fpa:workspace:create"}},
    "fpa_publisher": {"label": "FP&A publisher", "perms": _DECIDER | {"fpa:read", "fpa:publish"}},
    "investment_committee": {"label": "Investment committee", "perms": _DECIDER | {"fpa:read"}},
    "risk_manager": {"label": "Risk manager", "perms": _MANAGER},
    "credit_risk_analyst": {"label": "Credit risk analyst", "perms": _DECIDER},
    "operations_manager": {"label": "Operations manager", "perms": _MANAGER},
    "maintenance_engineer": {"label": "Maintenance engineer", "perms": _DECIDER},
    "procurement_owner": {"label": "Procurement owner", "perms": _MANAGER},
    "commercial_director": {"label": "Commercial director", "perms": _MANAGER},
    "hse_officer": {"label": "HSE officer", "perms": _DECIDER},
    "auditor": {"label": "Internal auditor (read and export only)",
                "perms": frozenset({"audit:export", "evidence:export", "audit:read_all", "fpa:read", "fpa:export",
                                    "fpa:optimization:read"})},
}
ALL_PERMISSIONS = sorted(MEMBER | ADMIN | frozenset().union(*(r["perms"] for r in ROLES.values())))


def roles_of(tenant_id: str, user_id: str) -> set[str]:
    rows = store.q("SELECT role FROM work_role WHERE tenant_id=%s AND user_id=%s", (tenant_id, user_id))
    return {r["role"] for r in rows if r["role"] in ROLES}


def people_with_role(tenant_id: str, role: str) -> list[str]:
    """The members of this organisation holding ``role`` (a person moved to another organisation drops out)."""
    members = tenancy.people_of(tenant_id)
    rows = store.q("SELECT user_id FROM work_role WHERE tenant_id=%s AND role=%s ORDER BY user_id", (tenant_id, role))
    return [r["user_id"] for r in rows if r["user_id"] in members]


def is_member(tenant_id: str, user_id: str) -> bool:
    return user_id in tenancy.people_of(tenant_id)


def permissions_of(tenant_id: str, user_id: str) -> set[str]:
    perms: set[str] = set()
    if not is_member(tenant_id, user_id):
        return perms
    perms |= MEMBER
    if tenancy.is_org_admin(user_id, tenant_id):
        perms |= ADMIN
    for r in roles_of(tenant_id, user_id):
        perms |= ROLES[r]["perms"]
    return perms


def need(tenant_id: str, user_id: str, perm: str, why: str | None = None) -> set[str]:
    have = permissions_of(tenant_id, user_id)
    if perm not in have:
        raise HTTPException(403, why or f"You do not have the permission {perm}.")
    return have


def grant(tenant_id: str, admin: str, user_id: str, role: str, on: bool, reason: str) -> None:
    """Grant or revoke a business role (organisation administrators; never to themselves, so nobody gives
    themselves decision authority)."""
    need(tenant_id, admin, "work:admin", "Only an administrator of this organisation assigns Work roles.")
    if role not in ROLES:
        raise HTTPException(422, f"Unknown role {role}.")
    if not is_member(tenant_id, user_id):
        raise HTTPException(404, "No such person in this organisation.")
    if user_id == admin:
        raise HTTPException(403, "Nobody grants or removes their own Work role: ask another administrator.")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters).")
    with store.tx() as cur:
        if on:
            cur.execute("INSERT INTO work_role (tenant_id, user_id, role, assigned_by) VALUES (%s,%s,%s,%s) "
                        "ON CONFLICT DO NOTHING", (tenant_id, user_id, role, admin))
        else:
            cur.execute("DELETE FROM work_role WHERE tenant_id=%s AND user_id=%s AND role=%s", (tenant_id, user_id, role))
        store.event(cur, tenant_id, "role_granted" if on else "role_revoked", actor_type="human", actor_id=admin,
                    correlation_id=f"role:{user_id}", reason=reason.strip(), payload={"user_id": user_id, "role": role})


def role_holders(tenant_id: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    members = tenancy.people_of(tenant_id)
    for r in store.q("SELECT user_id, role FROM work_role WHERE tenant_id=%s ORDER BY role, user_id", (tenant_id,)):
        if r["user_id"] in members and r["role"] in ROLES:
            out.setdefault(r["user_id"], []).append(r["role"])
    return out


def labels(roles: Iterable[str]) -> list[str]:
    return [ROLES[r]["label"] for r in roles if r in ROLES]
