"""Intercompany eliminations for the planning engine (M5 FF-FF-03, TS-P0-03).

The group plan is net of intercompany only if the adapter is given the eliminations: balanced rules (an internal sale
with its cost, a receivable with its payable, …) kept here, per organisation, by a person with the configure grant and
a reason, each change an audit event. An organisation with more than one entity must declare its position — rules, or
"no intercompany activity" certified by a named person — before a group plan is calculated: an empty list is never
assumed to mean "none". The engine validates every rule (``statements.validate_elimination``); the rules enter the plan's
input and so its hash.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from auto_ontology.server.work import permissions

from . import data, store

DDL = """
CREATE TABLE IF NOT EXISTS fpa_ic_rule (
    tenant_id text NOT NULL, rule_id text NOT NULL, seller text NOT NULL, buyer text NOT NULL, lines jsonb NOT NULL,
    amount double precision, pct double precision, entity_id text, base_line text, periods jsonb, note text,
    saved_by text NOT NULL, saved_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, rule_id));
CREATE TABLE IF NOT EXISTS fpa_ic_declaration (
    tenant_id text NOT NULL, version int NOT NULL, kind text NOT NULL CHECK (kind IN ('rules', 'none')),
    actor text NOT NULL, reason text NOT NULL, at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, version));
"""
_ready = False


def _ensure() -> None:
    global _ready
    if not _ready:
        store.ensure()
        with store.tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('fpa_ic_ddl'))")
            cur.execute(DDL)
        _ready = True


def _err(status: int, message: str) -> HTTPException:
    return HTTPException(status, {"code": "MISSING_INPUT" if status == 422 else "ACCESS_DENIED", "message": message})


def declaration(tenant_id: str) -> dict[str, Any] | None:
    _ensure()
    return store.q("SELECT * FROM fpa_ic_declaration WHERE tenant_id=%s ORDER BY version DESC LIMIT 1",
                   (tenant_id,), one=True)


def rules(tenant_id: str) -> list[dict[str, Any]]:
    _ensure()
    return store.q("SELECT * FROM fpa_ic_rule WHERE tenant_id=%s ORDER BY rule_id", (tenant_id,))


def eliminations(tenant_id: str, entity_ids: list[str]) -> list[dict[str, Any]]:
    """The engine's elimination rules for this organisation; NeedsSetup while a group of several entities has not
    declared its intercompany position."""
    decl = declaration(tenant_id)
    rs = rules(tenant_id)
    if len(entity_ids) > 1 and not decl:
        raise data.NeedsSetup("Intercompany is not declared for this group: add the elimination rules, or have a "
                              "person certify that the entities do not trade with each other (Admin → Modules).")
    if decl and decl["kind"] == "none":
        return []
    out = []
    for r in rs:
        rule = {"rule_id": r["rule_id"], "lines": list(r["lines"])}
        if r["amount"] is not None:
            rule["amount"] = float(r["amount"])
        else:
            rule.update(pct=float(r["pct"]), entity_id=r["entity_id"], base_line=r["base_line"])
        if r.get("periods"):
            rule["periods"] = list(r["periods"])
        out.append(rule)
    return out


def _need(tenant_id: str, actor: str, reason: str) -> str:
    permissions.need(tenant_id, actor, "fpa:configure", "Only an administrator of this organisation sets intercompany.")
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise _err(422, "Give a reason of at least 10 characters.")
    return reason


def _declare(cur: Any, tenant_id: str, kind: str, actor: str, reason: str) -> None:
    last = cur.execute("SELECT coalesce(max(version), 0) AS v FROM fpa_ic_declaration WHERE tenant_id=%s",
                       (tenant_id,)).fetchone()["v"]
    cur.execute("INSERT INTO fpa_ic_declaration (tenant_id, version, kind, actor, reason) VALUES (%s,%s,%s,%s,%s)",
                (tenant_id, last + 1, kind, actor, reason))


def save_rule(tenant_id: str, actor: str, rule: dict[str, Any], reason: str) -> dict[str, Any]:
    """Add or replace a rule; the engine checks it on the next plan calculation (and refuses an unbalanced one)."""
    reason = _need(tenant_id, actor, reason)
    from modules.budgeting_fpa.engine import statements as S  # noqa: PLC0415

    probe = {k: rule.get(k) for k in ("rule_id", "lines", "amount", "pct", "entity_id", "base_line") if rule.get(k)
             is not None}
    if rule.get("pct") is not None:  # a pct rule is checked against the plan's entities when the plan runs
        if rule.get("entity_id") not in data.hierarchy(tenant_id)["entities"]:
            raise _err(422, f"Unknown entity {rule.get('entity_id')} for the percentage rule.")
    else:
        try:
            S.validate_elimination(probe, None)  # the balance and amount checks need no plan
        except S.EngineInputError as exc:
            raise _err(422, str(exc)) from exc
    if not rule.get("seller") or not rule.get("buyer") or rule["seller"] == rule["buyer"]:
        raise _err(422, "Name the selling and the buying entity (two different entities).")
    _ensure()
    with store.tx() as cur:
        cur.execute("""INSERT INTO fpa_ic_rule (tenant_id, rule_id, seller, buyer, lines, amount, pct, entity_id, base_line,
                       periods, note, saved_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (tenant_id, rule_id) DO UPDATE SET seller=excluded.seller, buyer=excluded.buyer,
                       lines=excluded.lines, amount=excluded.amount, pct=excluded.pct, entity_id=excluded.entity_id,
                       base_line=excluded.base_line, periods=excluded.periods, note=excluded.note,
                       saved_by=excluded.saved_by, saved_at=now()""",
                    (tenant_id, rule["rule_id"], rule["seller"], rule["buyer"], store.j(rule["lines"]), rule.get("amount"),
                     rule.get("pct"), rule.get("entity_id"), rule.get("base_line"),
                     store.j(rule["periods"]) if rule.get("periods") else None, rule.get("note"), actor))
        _declare(cur, tenant_id, "rules", actor, reason)
        store.event(cur, tenant_id, "fpa_ic_rule_saved", actor_type="human", actor_id=actor,
                    correlation_id=f"fpa-ic:{rule['rule_id']}", reason=reason[:300], origin_service="fpa",
                    payload={"rule": {k: v for k, v in rule.items() if k != "note"}})
    _changed(tenant_id)
    return {"rules": rules(tenant_id), "declaration": declaration(tenant_id)}


def delete_rule(tenant_id: str, actor: str, rule_id: str, reason: str) -> dict[str, Any]:
    reason = _need(tenant_id, actor, reason)
    _ensure()
    with store.tx() as cur:
        if not cur.execute("DELETE FROM fpa_ic_rule WHERE tenant_id=%s AND rule_id=%s RETURNING rule_id",
                           (tenant_id, rule_id)).fetchone():
            raise _err(404, "No such intercompany rule.")
        _declare(cur, tenant_id, "rules", actor, reason)
        store.event(cur, tenant_id, "fpa_ic_rule_deleted", actor_type="human", actor_id=actor,
                    correlation_id=f"fpa-ic:{rule_id}", reason=reason[:300], origin_service="fpa", payload={"rule": rule_id})
    _changed(tenant_id)
    return {"rules": rules(tenant_id), "declaration": declaration(tenant_id)}


def certify_none(tenant_id: str, actor: str, reason: str) -> dict[str, Any]:
    """A named person certifies the group's entities do not trade with each other; refused while rules exist."""
    reason = _need(tenant_id, actor, reason)
    if rules(tenant_id):
        raise _err(409, "Intercompany rules exist: delete them before certifying that there is no intercompany activity.")
    with store.tx() as cur:
        _declare(cur, tenant_id, "none", actor, reason)
        store.event(cur, tenant_id, "fpa_ic_none_certified", actor_type="human", actor_id=actor,
                    correlation_id=f"fpa-ic:{tenant_id}", reason=reason[:300], origin_service="fpa", payload={})
    _changed(tenant_id)
    return {"rules": [], "declaration": declaration(tenant_id)}


def _changed(tenant_id: str) -> None:
    from . import model  # noqa: PLC0415

    model.clear(tenant_id)
