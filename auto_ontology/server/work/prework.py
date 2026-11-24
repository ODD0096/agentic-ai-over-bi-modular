"""Agent pre-work: a decision package prepared for a human-owned work item (spec §8, §9.1; ADR-WORK-003, -008).

An ``agent_work_run`` records the run; it never writes the item's owner or state (AC-13, AC-52). A run:

1. gathers evidence the governed way (:mod:`evidence`): the module's dashboard figures, approved forecasts, the
   process's baseline evidence, and document passages read *with the owner's access*; no model writes SQL (ADR-14);
2. asks the module's ``work_preparer`` agent (its own prompt files) for a summary, facts citing evidence ids, one
   option per allowed route, a recommendation and the unknowns;
3. checks every figure of every fact against the evidence it cites with the strict grounding check
   (``server/grounding.py``): a supported fact becomes a VERIFIED claim linked to its evidence, an unsupported one an
   UNSUPPORTED claim shown as such (AC-35); options naming a route the step does not have are dropped; a decision
   step always shows its routes (from the template) even when the model fails;
4. stores the package, its options and claims in one transaction, superseding the earlier package.

A failed run leaves the item exactly as it was, with its readiness set to failed (AC-24). A run on unchanged sources
is not repeated (§8.3 de-duplication).

Step 03 (governed AI pre-work): the run is the logical agent ``ff.work.decision_preparer``. Its system prompt is the
bundle of the one resolver (``ai_governance.resolver.resolve_bundle``: locked platform policy, ``work/prepare``, the
module's ``work_prepare``, the organisation's *approved active* revision), pinned when the run is queued
(``agent_work_run.prompt_pin``) and resolved again from exactly those revisions when it runs; a bundle that cannot be
resolved fails the run before any model call (never a silent fallback; S03-A3-07). Each evidence reader runs only
when the tool policy allows it for the origin (``ai_governance.policy``: declared ∩ deployed ∩ origin ∩ scope);
``data.sql_read`` is never among them (ADR-14). Every model call is recorded with the pin in ``ai_agent_run``.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field

from auto_ontology.server import agents_registry, ai_budget, grounding, tenancy

from . import evidence, items, permissions, store, templates

logger = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"
TOOL_POLICY = "work-prepare-1: dashboards, approved forecasts, documents with the owner's access; no SQL (ADR-14)"
AGENT_ID = "work_preparer"
LOGICAL_AGENT = "ff.work.decision_preparer"


class FactOut(BaseModel):
    statement: str
    evidence: list[str] = Field(default_factory=list)


class OptionOut(BaseModel):
    route_key: str | None = None
    title: str
    recommendation: str = ""
    pros: list[str] = Field(default_factory=list)
    cons: list[str] = Field(default_factory=list)
    impact: str = ""
    evidence: list[str] = Field(default_factory=list)
    required_checks: list[str] = Field(default_factory=list)


class PackageOut(BaseModel):
    summary: str
    facts: list[FactOut] = Field(default_factory=list)
    options: list[OptionOut] = Field(default_factory=list)
    recommended_route: str | None = None
    unknowns: list[str] = Field(default_factory=list)


# ----------------------------------------------------------------------------------------------- prompts and agent


def module_agent(module_id: str | None) -> dict[str, Any]:
    """The module's ``work_preparer`` agent (provider, model), else the platform default."""
    if module_id:
        try:
            from modules._platform import registry  # noqa: PLC0415

            m = registry.get(module_id)
            if m and AGENT_ID in m.agents():
                return m.agents()[AGENT_ID]
        except Exception as exc:  # noqa: BLE001
            logger.info("module agent unreadable: %s", exc)
    return {"provider": "openai", "model": "sonnet-cli", "max_tokens": 3000}


def prompt(name: str, module_id: str | None, organisation: str) -> str:
    """The platform prompt for this step, followed by the module's own addition (``modules/<id>/prompts/work_<name>.md``)."""
    text = (PROMPTS / f"{name}.md").read_text().replace("{organisation}", organisation)
    if module_id:
        try:
            from modules._platform import registry  # noqa: PLC0415

            m = registry.get(module_id)
            if m and (m.path / "prompts" / f"work_{name}.md").exists():
                text += "\n\n" + m.prompt(f"work_{name}")
        except Exception as exc:  # noqa: BLE001
            logger.info("module prompt unreadable: %s", exc)
    return text


def _call(agent: dict[str, Any], system: str, user: str, schema: type[BaseModel]) -> Any:
    from modules._platform.providers import structured  # noqa: PLC0415

    return structured(agent, [{"role": "system", "content": system}, {"role": "user", "content": user}], schema)


# ----------------------------------------------------------------------------------------------- queueing


def _set_readiness(cur: Any, tenant_id: str, item_id: str, readiness: str) -> None:
    """Readiness is a derived label for the screens; it is not the item's state and does not bump its version."""
    cur.execute("UPDATE work_item SET readiness=%s WHERE tenant_id=%s AND id=%s", (readiness, tenant_id, item_id))


def origin_for(mode: str) -> str:
    """The Step 03 invocation origin of a preparation run: the owner's request (ASSIST) or the Work runtime."""
    return "explicit_owner_request" if mode == "ASSIST" else "work_auto_prepare"


def _pin(tenant_id: str, module_id: str | None, origin: str) -> tuple[dict[str, Any] | None, str | None]:
    """The prompt bundle pinned when the run is queued; (None, why) when it cannot be resolved now (the run then
    resolves it when it starts, and fails closed if it still cannot)."""
    from auto_ontology.server.ai_governance import resolver  # noqa: PLC0415

    try:
        return resolver.resolve_bundle(tenant_id, LOGICAL_AGENT, module_id=module_id).pin(origin), None
    except resolver.BundleUnavailable as exc:
        return None, str(exc)[:300]


def queue(cur: Any, tenant_id: str, item: dict[str, Any], *, requested_by: str, trigger: str, cid: str,
          mode: str = "AUTO_PREPARE") -> dict[str, Any]:
    origin = origin_for(mode)
    pin, pin_error = _pin(tenant_id, item.get("module_id"), origin)
    run = store.row(cur.execute(
        """INSERT INTO agent_work_run (tenant_id, work_item_id, agent_id, trigger, mode, tool_policy_version, requested_by,
               on_behalf_of, logical_agent, invocation_origin, prompt_bundle_hash, prompt_pin)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (tenant_id, item["id"], AGENT_ID, trigger, mode, TOOL_POLICY, requested_by,
         item.get("human_owner_id") or item.get("created_by"), LOGICAL_AGENT, origin,
         (pin or {}).get("bundle_hash"), store.j(pin) if pin else None)).fetchone())
    _set_readiness(cur, tenant_id, item["id"], "queued")
    cur.execute("INSERT INTO work_outbox (tenant_id, event_type, payload, idempotency_key) VALUES (%s,'prepare',%s,%s)",
                (tenant_id, store.j({"run_id": run["id"]}), f"prepare:{run['id']}"))
    store.event(cur, tenant_id, "agent_run_queued", actor_type="system" if requested_by.startswith("system") else "human",
                actor_id=requested_by, correlation_id=cid, work_item_id=item["id"], process_id=item.get("process_id"),
                payload={"run_id": run["id"], "trigger": trigger, "mode": mode, "tool_policy": TOOL_POLICY,
                         "agent": LOGICAL_AGENT, "prompt_bundle_hash": (pin or {}).get("bundle_hash"),
                         **({"pin_deferred": pin_error} if pin_error else {})})
    return run


def request(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any]:
    """The owner (or a manager) asks the agent to prepare (ASSIST). Refused while a run is under way; a fully verified
    package on unchanged sources is returned instead of running again (§8.3); anything less is prepared again."""
    perms = permissions.need(tenant_id, user_id, "work:prepare_agent")
    it = items.get(tenant_id, user_id, item_id)
    if items.is_legacy(it):
        raise HTTPException(409, "A legacy item is run in Tasks.")
    if not (it["human_owner_id"] == user_id or "work:assign" in perms):
        raise HTTPException(403, "Only the item's owner or a manager asks the agent to prepare it.")
    if it["state"] in items.TERMINAL:
        raise HTTPException(409, "This item is finished.")
    running = store.q("SELECT id FROM agent_work_run WHERE tenant_id=%s AND work_item_id=%s AND run_state IN ('QUEUED','RUNNING')",
                      (tenant_id, item_id))
    if running:
        raise HTTPException(409, "The agent is already preparing this item.")
    pkg = current_package(tenant_id, item_id)
    if pkg and pkg["status"] == "VERIFIED" and freshness(tenant_id, user_id, pkg)["fresh"]:
        return {"run": None, "unchanged": True, "package_id": pkg["id"],
                "message": "The sources have not changed since the last preparation: nothing to redo."}
    with store.tx() as cur:
        run = queue(cur, tenant_id, it, requested_by=user_id, trigger="requested", cid=items.correlation(), mode="ASSIST")
    from . import runtime  # noqa: PLC0415

    runtime.wake()
    return {"run": run, "unchanged": False}


# ----------------------------------------------------------------------------------------------- the run


def _decision_step(tenant_id: str, item: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """The template step behind the item (with its routes) and the process, or (None, None) for standalone work."""
    if not item.get("step_instance_id"):
        return None, None
    st = store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND id=%s", (tenant_id, item["step_instance_id"]),
                 one=True)
    p = store.q("SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s", (tenant_id, item["process_id"]), one=True)
    v = store.q("SELECT definition FROM process_template_version WHERE tenant_id=%s AND id=%s",
                (tenant_id, p["template_version_id"]), one=True)
    step = next((s for s in v["definition"]["steps"] if s["key"] == st["step_key"]), None)
    p["module_id"] = v["definition"].get("module_id")
    p["definition"] = v["definition"]
    return step, p


def _route_view(defn: dict[str, Any], step: dict[str, Any]) -> list[dict[str, Any]]:
    by = {s["key"]: s for s in defn["steps"]}
    return [{"key": r["key"], "title": r["title"], "next_step": r["next"],
             "next_title": by[r["next"]].get("title") or templates.STEP_LABEL[by[r["next"]]["type"]]}
            for r in step.get("routes") or []]


def tools_for(tenant_id: str, origin: str) -> dict[str, Any]:
    """The evidence readers the decision preparer really gets from this origin (declared ∩ deployed ∩ origin ∩ the
    organisation's switch), with the refusals; ``data.sql_read`` is never declared, so never among them (ADR-14)."""
    from auto_ontology.server.ai_governance import policy  # noqa: PLC0415

    return policy.effective_tools(LOGICAL_AGENT, origin, policy.Scope(tenant_id))


def gather(tenant_id: str, item: dict[str, Any], proc: dict[str, Any] | None, on_behalf_of: str,
           tools: set[str] | frozenset[str] | None = None) -> list[dict[str, Any]]:
    """The governed evidence of an item. *tools* (from :func:`tools_for`) limits which readers run; None = all the
    preparer's readers (callers outside a run)."""
    def ok(t: str) -> bool:
        return tools is None or t in tools

    module_id = item.get("module_id") or (proc or {}).get("module_id")
    refs = evidence.setup_facts(tenant_id, proc, ((proc.get("definition") or {}).get("instance_setup") or {}).get("form")) \
        if proc and ok("work.setup_facts") else []
    if proc and ok("work.step_inputs"):
        refs += evidence.step_inputs(tenant_id, proc, proc.get("definition"))
    if ok("work.dashboard_facts"):
        refs += evidence.dashboard_facts(tenant_id, on_behalf_of, module_id, variances=True)
    from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

    if ok("work.forecast_facts") and not fpa_forecast.limited(tenant_id, on_behalf_of):
        refs += evidence.forecast_facts(tenant_id)
    query = " ".join(x for x in (item["title"].split(" · ")[-1], (proc or {}).get("title"), item.get("description")) if x)
    if ok("work.document_passages"):
        refs += evidence.document_passages(tenant_id, on_behalf_of, query[:300], k=5)
    return refs


class PreparationRefused(RuntimeError):
    """The run may not call the model (agent switched off, bundle unavailable, model profile invalid): FAILED, the
    item exactly as it was, the owner can ask again once it is resolved."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def _governed(tenant_id: str, r: dict[str, Any], module_id: str | None, cid: str, item: dict[str, Any]) -> Any:
    """The run's pinned bundle (re-pinned on a safety revocation), after the organisation's switch; raises
    :class:`PreparationRefused` instead of ever substituting another prompt."""
    from auto_ontology.server.ai_governance import resolver, revisions  # noqa: PLC0415

    try:
        if not revisions.agent_enabled(tenant_id, LOGICAL_AGENT):
            raise PreparationRefused("AGENT_DISABLED", "the decision preparer is switched off for the organisation "
                                                       "(Admin → Agents)")
    except PreparationRefused:
        raise
    except Exception as exc:  # noqa: BLE001 — unknown ⇒ not allowed (fail closed)
        raise PreparationRefused("PROMPT_BUNDLE_UNAVAILABLE", f"the agent registry could not be read "
                                                              f"({type(exc).__name__})") from exc
    pin = r.get("prompt_pin")
    origin = r.get("invocation_origin") or origin_for(r.get("mode") or "AUTO_PREPARE")
    try:
        try:
            b = resolver.resolve_bundle(tenant_id, LOGICAL_AGENT, pinned=pin) if pin else \
                resolver.resolve_bundle(tenant_id, LOGICAL_AGENT, module_id=module_id)
        except resolver.BundleRevoked as exc:
            b = resolver.resolve_bundle(tenant_id, LOGICAL_AGENT, module_id=module_id)
            with store.tx() as cur:
                store.event(cur, tenant_id, "agent_run_repinned", actor_type="system", actor_id="system:prompt_policy",
                            correlation_id=cid, work_item_id=item["id"], process_id=item.get("process_id"),
                            reason=str(exc)[:300], payload={"run_id": r["id"], "from": (pin or {}).get("bundle_hash"),
                                                            "to": b.bundle_hash})
            pin = None
    except resolver.BundleUnavailable as exc:
        raise PreparationRefused(exc.code, str(exc)) from exc
    if not pin:
        store.q("UPDATE agent_work_run SET prompt_bundle_hash=%s, prompt_pin=%s WHERE tenant_id=%s AND id=%s",
                (b.bundle_hash, store.j(b.pin(origin)), tenant_id, r["id"]))
    return b, origin


def check_model(agent: dict[str, Any]) -> None:
    """The model wiring the module declares must be one the provider layer can run (AR-15): no silent substitute."""
    prov = (agent.get("provider") or "openai").lower()
    if prov not in ("openai", "anthropic") or not str(agent.get("model") or "").strip():
        raise PreparationRefused("MODEL_PROFILE_INVALID", f"provider {prov!r} / model {agent.get('model')!r} is not a "
                                                          "configured model profile")


def source_hash(refs: list[dict[str, Any]]) -> str:
    return store.sha256(sorted(f"{r['source_type']}|{r['source_id']}|{r.get('source_version')}" for r in refs))


def _grounded(text: str, cited: list[dict[str, Any]]) -> list[str]:
    ev = grounding.Evidence("\n".join(c["statement"] for c in cited if c.get("statement")))
    return grounding.ungrounded(text, ev)


def run(tenant_id: str, run_id: str) -> None:
    """Carry out one queued run (the worker calls this after commit)."""
    r = store.q("UPDATE agent_work_run SET run_state='RUNNING', started_at=now() WHERE tenant_id=%s AND id=%s "
                "AND run_state='QUEUED' RETURNING *", (tenant_id, run_id), one=True)
    if not r:
        return
    item = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND id=%s", (tenant_id, r["work_item_id"]), one=True)
    tenant = tenancy._load(tenant_id)
    cid = items.correlation()
    owner = r["on_behalf_of"] or item["created_by"]
    with store.tx() as cur:
        _set_readiness(cur, tenant_id, item["id"], "preparing")
        store.event(cur, tenant_id, "agent_run_started", actor_type="agent", actor_id=f"agent:{AGENT_ID}",
                    on_behalf_of=owner, correlation_id=cid, work_item_id=item["id"], process_id=item.get("process_id"),
                    payload={"run_id": run_id, "tool_policy": TOOL_POLICY})
    try:
        step, proc = _decision_step(tenant_id, item)
        module_id = item.get("module_id") or (proc or {}).get("module_id")
        bundle, origin = _governed(tenant_id, r, module_id, cid, item)
        check_model(module_agent(module_id))
        tools = tools_for(tenant_id, origin)
        if proc and step:
            # evidence is read on the owner's behalf: re-check NOW that they may still work on this step (S04-R4-09);
            # a role or scope lost since the step was assigned stops the run before any source is read
            from . import scope_guard  # noqa: PLC0415

            why = scope_guard.check(tenant_id, proc, step, owner)
            role = (step.get("assignee") or {}).get("role")
            if not why and role and owner != item.get("created_by") and role not in permissions.roles_of(tenant_id, owner):
                why = "no longer holds the step's role"
            if why:
                raise PermissionError(f"The person this preparation works for {why}; nothing was read.")
        refs = gather(tenant_id, item, proc, owner, set(tools["allowed"]))
        process_refs = store.q("SELECT * FROM evidence_reference WHERE tenant_id=%s AND subject_type='process' "
                               "AND subject_id=%s ORDER BY id", (tenant_id, item.get("process_id") or "")) if proc else []
        usable = [x for x in refs if x.get("authority") != "untrusted"]
        routes = _route_view(proc["definition"], step) if step and step.get("routes") else []
        out, model_error = None, None
        all_refs = usable + [{**p, "existing_id": p["id"]} for p in process_refs]
        if "work.process_evidence" not in tools["allowed"]:
            process_refs, all_refs = [], usable
        if all_refs:
            listing = "\n".join(f"E{i + 1}: {x['statement']}" for i, x in enumerate(all_refs))
            user = (f"Work item: {item['title']}\n{item.get('description') or ''}\n"
                    + (f"Process: {proc['title']} (setup: {store.j(proc.get('setup') or {})})\n" if proc else "")
                    + (f"Step: {step.get('title')}\nRoutes the person may choose:\n"
                       + "\n".join(f"- {x['key']}: {x['title']} (then: {x['next_title']})" for x in routes) + "\n"
                       if routes else "This item has no routes: write the summary, facts and unknowns only.\n")
                    + f"\nEvidence:\n{listing}")
            agent = module_agent(module_id)
            # the pinned, resolved bundle is what runs (S03-A3-01); its hash goes in the run's ledger pin (S04-R4-09)
            system = bundle.text(organisation=tenant.display_name if tenant else "the organisation")
            with store.tx() as cur:  # what this run executes with, pinned in the ledger (S04-R4-09); no prompt text
                store.event(cur, tenant_id, "agent_run_pinned", actor_type="agent", actor_id=f"agent:{AGENT_ID}",
                            on_behalf_of=owner, correlation_id=cid, work_item_id=item["id"],
                            process_id=item.get("process_id"),
                            payload={"run_id": run_id, "agent": AGENT_ID, "provider": agent.get("provider"),
                                     "model": agent.get("model"), "prompt_sha256": store.sha256(system),
                                     "tool_policy": TOOL_POLICY, "evidence_refs": len(all_refs),
                                     "evidence_hash": store.sha256([x.get("source_id") or x.get("id") for x in all_refs]),
                                     "owner_revalidated": bool(proc and step)})
            try:
                with ai_budget.for_tenant(tenant_id, "work", subject=("work_item", item["id"])), \
                        agents_registry.acting(pin=bundle.pin(origin)):
                    out = _call(agent, system, user, PackageOut)
                if out is None:
                    model_error = "The agent's answer could not be read."
            except Exception as exc:  # noqa: BLE001 — the run fails visibly; the item stays as it was
                model_error = str(exc)[:300]
        _store_package(tenant_id, item, r, step, routes, usable, process_refs, out, model_error, cid,
                       tools={**tools, "prompt_bundle_hash": bundle.bundle_hash})
    except Exception as exc:  # noqa: BLE001
        logger.warning("Work preparation %s failed: %s", run_id, exc)
        with store.tx() as cur:
            cur.execute("UPDATE agent_work_run SET run_state='FAILED', ended_at=now(), error=%s WHERE tenant_id=%s AND id=%s",
                        (str(exc)[:500], tenant_id, run_id))
            _set_readiness(cur, tenant_id, item["id"], "failed")
            store.event(cur, tenant_id, "agent_run_failed", actor_type="agent", actor_id=f"agent:{AGENT_ID}",
                        on_behalf_of=owner, correlation_id=cid, work_item_id=item["id"], process_id=item.get("process_id"),
                        reason=str(exc)[:300], payload={"run_id": run_id,
                                                        **({"code": exc.code} if isinstance(exc, PreparationRefused)
                                                           else {})})


def allowed_options(options: list[OptionOut], route_keys: list[str]) -> list[OptionOut]:
    """The model's options that name a route of the step, one per route (an invented route is dropped: AR-17)."""
    seen: set[str] = set()
    out = []
    for o in options:
        if o.route_key not in route_keys or o.route_key in seen:
            continue
        seen.add(o.route_key)
        out.append(o)
    return out


def _store_package(tenant_id: str, item: dict[str, Any], run_row: dict[str, Any], step: dict[str, Any] | None,
                   routes: list[dict[str, Any]], refs: list[dict[str, Any]], process_refs: list[dict[str, Any]],
                   out: PackageOut | None, model_error: str | None, cid: str,
                   tools: dict[str, Any] | None = None) -> None:
    run_id = run_row["id"]
    owner = run_row["on_behalf_of"]
    route_keys = [x["key"] for x in routes]
    with store.tx() as cur:
        new_ids = evidence.store_refs(cur, tenant_id, "work_item", item["id"], refs)
        all_refs = [{**x, "id": i} for x, i in zip(refs, new_ids)] + process_refs
        by_e = {f"E{i + 1}": x for i, x in enumerate(all_refs)}
        h = source_hash(all_refs)
        facts_out = out.facts if out else []
        verified = unsupported = 0
        cur.execute("UPDATE decision_package SET superseded_at=now() WHERE tenant_id=%s AND work_item_id=%s "
                    "AND superseded_at IS NULL", (tenant_id, item["id"]))
        pkg = store.row(cur.execute(
            """INSERT INTO decision_package (tenant_id, work_item_id, status, summary, recommendation, unknowns, source_hash,
                   created_by_run_id, model) VALUES (%s,%s,'DRAFT',%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, item["id"], (out.summary if out else "") or (
                f"The agent could not prepare this decision: {model_error}" if model_error else
                "No evidence could be read for this item: request evidence or escalate."),
             out.recommended_route if out and out.recommended_route in route_keys else None,
             store.j((out.unknowns if out else []) or ([] if all_refs else ["No governed source returned evidence for this item."])),
             h, run_id, (module_agent(item.get("module_id")) or {}).get("model"))).fetchone())
        claim_ids_by_e: dict[str, list[str]] = {}
        for n, f in enumerate(facts_out[:12]):
            cited = [by_e[e] for e in f.evidence if e in by_e and by_e[e].get("authority") != "untrusted"]
            bad = _grounded(f.statement, cited) if cited else ["no evidence cited"]
            state = "VERIFIED" if cited and not bad else "UNSUPPORTED"
            verified += state == "VERIFIED"
            unsupported += state != "VERIFIED"
            c = store.row(cur.execute(
                """INSERT INTO evidence_claim (tenant_id, package_id, statement, kind, verification_state, detail, ordinal)
                   VALUES (%s,%s,%s,'fact',%s,%s,%s) RETURNING *""",
                (tenant_id, pkg["id"], f.statement[:600], state,
                 "" if state == "VERIFIED" else f"Not found in the cited evidence: {', '.join(bad)}", n)).fetchone())
            for e in f.evidence:
                if e in by_e:
                    claim_ids_by_e.setdefault(e, []).append(c["id"])
            for x in cited:
                cur.execute("""INSERT INTO evidence_claim_link (tenant_id, claim_id, evidence_ref_id, relation, location,
                                   verification_state, verified_at, validator_ref) VALUES (%s,%s,%s,'supports',%s,%s,now(),%s)""",
                            (tenant_id, c["id"], x["id"], x["locator"], state, "grounding.strict"))
        # options: only the step's routes; one per route; the template's routes fill in what the model did not give
        seen: set[str] = set()
        rank = 0
        for o in allowed_options(out.options if out else [], route_keys):
            seen.add(o.route_key)
            cited = [by_e[e] for e in o.evidence if e in by_e]
            text = " ".join([o.title, o.recommendation, o.impact, *o.pros, *o.cons])
            bad = _grounded(text, [by_e[k] for k in by_e])
            route = next(x for x in routes if x["key"] == o.route_key)
            cur.execute(
                """INSERT INTO decision_option (tenant_id, package_id, option_key, title, recommendation, pros, cons, impact,
                       required_checks, route_key, next_step, rank, claim_ids, evidence_refs, origin, status, status_reason)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'agent',%s,%s)""",
                (tenant_id, pkg["id"], o.route_key, o.title[:160], o.recommendation[:600], store.j(o.pros[:6]),
                 store.j(o.cons[:6]), o.impact[:400], store.j(o.required_checks[:6]), o.route_key, route["next_title"],
                 rank, sorted({c for e in o.evidence for c in claim_ids_by_e.get(e, [])}), [x["id"] for x in cited],
                 "UNSUPPORTED_FIGURES" if bad else "PROPOSED",
                 f"Figures not found in the evidence: {', '.join(bad)}" if bad else None))
            rank += 1
        for x in routes:
            if x["key"] in seen:
                continue
            cur.execute(
                """INSERT INTO decision_option (tenant_id, package_id, option_key, title, recommendation, route_key, next_step,
                       rank, origin, status, status_reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'template','PROPOSED',%s)""",
                (tenant_id, pkg["id"], x["key"], x["title"], "", x["key"], x["next_title"], rank,
                 "A route of the process; the agent gave no analysis for it."))
            rank += 1
        status = ("INSUFFICIENT_EVIDENCE" if not verified else "VERIFIED" if not unsupported else "PARTIALLY_VERIFIED")
        cur.execute("UPDATE decision_package SET status=%s, verified_at=CASE WHEN %s THEN now() END WHERE tenant_id=%s AND id=%s",
                    (status, status == "VERIFIED", tenant_id, pkg["id"]))
        failed = model_error is not None and out is None
        cur.execute("UPDATE agent_work_run SET run_state=%s, ended_at=now(), source_hash=%s, result_ref=%s, error=%s, "
                    "steps=%s, model=%s WHERE tenant_id=%s AND id=%s",
                    ("FAILED" if failed else "READY_FOR_REVIEW", h, pkg["id"], model_error,
                     store.j([{"tool": "dashboard_facts", "found": sum(1 for x in refs if x["source_type"] == "DASHBOARD_FIGURE")},
                              {"tool": "approved_forecasts", "found": sum(1 for x in refs if x["source_type"] == "FORECAST")},
                              {"tool": "documents", "found": sum(1 for x in refs if x["source_type"] == "DOCUMENT_PASSAGE")},
                              {"tool": "process_evidence", "found": len(process_refs)},
                              {"tool": "grounding_check", "verified": verified, "unsupported": unsupported},
                              {"tool": "tool_policy", "allowed": (tools or {}).get("allowed"),
                               "denied": [d["tool"] for d in (tools or {}).get("denied") or []],
                               "policy_version": (tools or {}).get("policy_version"),
                               "prompt_bundle_hash": (tools or {}).get("prompt_bundle_hash")}]),
                     pkg["model"], tenant_id, run_id))
        _set_readiness(cur, tenant_id, item["id"], "failed" if failed else
                       ("prepared" if status != "INSUFFICIENT_EVIDENCE" else "needs_evidence"))
        store.event(cur, tenant_id, "evidence_added", actor_type="agent", actor_id=f"agent:{AGENT_ID}", on_behalf_of=owner,
                    correlation_id=cid, work_item_id=item["id"], process_id=item.get("process_id"),
                    payload={"run_id": run_id, "references": len(new_ids)}, source_versions={"hash": h})
        store.event(cur, tenant_id, "agent_run_finished" if not failed else "agent_run_failed", actor_type="agent",
                    actor_id=f"agent:{AGENT_ID}", on_behalf_of=owner, correlation_id=cid, work_item_id=item["id"],
                    process_id=item.get("process_id"), reason=model_error,
                    payload={"run_id": run_id, "package": pkg["id"], "status": status, "verified": verified,
                             "unsupported": unsupported})


# ----------------------------------------------------------------------------------------------- reading


def current_package(tenant_id: str, item_id: str) -> dict[str, Any] | None:
    return store.q("SELECT * FROM decision_package WHERE tenant_id=%s AND work_item_id=%s AND superseded_at IS NULL "
                   "ORDER BY created_at DESC LIMIT 1", (tenant_id, item_id), one=True)


def freshness(tenant_id: str, viewer: str, pkg: dict[str, Any]) -> dict[str, Any]:
    """Whether every source the package relies on is still the version it read (AC-38)."""
    refs = store.q("""SELECT DISTINCT e.* FROM evidence_reference e JOIN evidence_claim_link l ON l.tenant_id=e.tenant_id
                       AND l.evidence_ref_id=e.id JOIN evidence_claim c ON c.tenant_id=l.tenant_id AND c.id=l.claim_id
                       WHERE c.tenant_id=%s AND c.package_id=%s""", (tenant_id, pkg["id"]))
    stale, unavailable = [], []
    for r in refs:
        st = evidence.recheck(tenant_id, viewer, r)["state"]
        if st == "STALE":
            stale.append(r["id"])
        elif st in ("UNAVAILABLE",):
            unavailable.append(r["id"])
    return {"fresh": not stale and not unavailable, "stale": stale, "unavailable": unavailable, "checked": len(refs)}


def package_view(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any]:
    it = items.get(tenant_id, user_id, item_id)
    if items.is_legacy(it):
        return {"package": None, "legacy": True}
    pkg = current_package(tenant_id, item_id)
    runs = store.q("SELECT id, run_state, trigger, mode, requested_by, on_behalf_of, error, steps, created_at, started_at, "
                   "ended_at, model, tool_policy_version, logical_agent, invocation_origin, prompt_bundle_hash "
                   "FROM agent_work_run WHERE tenant_id=%s AND work_item_id=%s "
                   "ORDER BY created_at DESC LIMIT 5", (tenant_id, item_id))
    step, proc = _decision_step(tenant_id, it) if it.get("step_instance_id") else (None, None)
    if proc:
        from . import scope_guard  # noqa: PLC0415

        # evidence read: the viewer's data scope is re-checked at every read (S04-R4-01/R4-09)
        denied = scope_guard.viewer(tenant_id, proc, user_id)
        if denied:
            return {"package": None, "options": [], "claims": [], "runs": [], "fresh": None,
                    "scope_denied": f"Evidence hidden: your FP&A data scope {denied}."}
    if not pkg:
        return {"package": None, "options": [], "claims": [], "runs": runs, "fresh": None}
    if proc and step:
        from . import scope_guard  # noqa: PLC0415

        # a preparation made on behalf of someone who has since lost the step's scope is stale, not silently reused
        run = store.q("SELECT on_behalf_of FROM agent_work_run WHERE tenant_id=%s AND id=%s",
                      (tenant_id, pkg.get("created_by_run_id") or ""), one=True) if pkg.get("created_by_run_id") else None
        who = (run or {}).get("on_behalf_of")
        lost = scope_guard.check(tenant_id, proc, step, who) if who else None
        if lost:
            pkg = {**pkg, "status": "STALE", "stale_reason": f"Prepared for someone who {lost}."}
    opts = store.q("SELECT * FROM decision_option WHERE tenant_id=%s AND package_id=%s ORDER BY (origin='alternative'), rank, id",
                   (tenant_id, pkg["id"]))
    claims = store.q("SELECT * FROM evidence_claim WHERE tenant_id=%s AND package_id=%s ORDER BY ordinal", (tenant_id, pkg["id"]))
    fr = freshness(tenant_id, user_id, pkg)
    if not fr["fresh"] and fr["stale"]:
        pkg = {**pkg, "status": "STALE"}
    return {"package": pkg, "options": opts, "claims": claims, "runs": runs, "fresh": fr}


# ----------------------------------------------------------------------------------------------- alternatives


def alternative(tenant_id: str, user_id: str, item_id: str, ask: str) -> dict[str, Any]:
    """A draft third route the person asked for: never executable until it maps to a route of the step (§3.3)."""
    permissions.need(tenant_id, user_id, "work:prepare_agent")
    it = items.get(tenant_id, user_id, item_id)
    if items.is_legacy(it):
        raise HTTPException(409, "Not for legacy items.")
    ask = (ask or "").strip()
    if len(ask) < 5:
        raise HTTPException(422, "Say what alternative you want (at least 5 characters).")
    pkg = current_package(tenant_id, item_id)
    if not pkg:
        raise HTTPException(409, "Prepare the item first: an alternative builds on the evidence.")
    step, proc = _decision_step(tenant_id, it)
    routes = _route_view(proc["definition"], step) if step and step.get("routes") else []
    refs = evidence.current_refs(tenant_id, it)
    refs = [r for r in refs if r["authority"] != "untrusted" and evidence.recheck(tenant_id, user_id, r)["state"]
            not in ("RESTRICTED", "UNAVAILABLE")]
    by_e = {f"E{i + 1}": r for i, r in enumerate(refs)}
    tenant = tenancy._load(tenant_id)
    module_id = it.get("module_id") or (proc or {}).get("module_id")
    user = (f"Decision: {it['title']}\nRoutes:\n" + "\n".join(f"- {x['key']}: {x['title']}" for x in routes)
            + "\nEvidence:\n" + "\n".join(f"{k}: {r['statement']}" for k, r in by_e.items()) + f"\n\nThe person asks: {ask}")
    from auto_ontology.server.ai_governance import resolver  # noqa: PLC0415

    try:
        bundle = resolver.resolve_bundle(tenant_id, LOGICAL_AGENT, module_id=module_id, mode="alternative")
    except resolver.BundleUnavailable as exc:
        raise HTTPException(503, f"The agent's approved prompt could not be resolved ({exc.code}); try again.") from exc
    try:
        with ai_budget.for_tenant(tenant_id, "work", subject=("work_item", it["id"])), \
                agents_registry.acting(pin=bundle.pin("explicit_owner_request")):
            o = _call(module_agent(module_id), bundle.text(organisation=tenant.display_name if tenant else ""),
                      user, OptionOut)
    except ai_budget.AIGateError as exc:
        raise ai_budget.http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"The agent is not available: {str(exc)[:200]}") from exc
    if o is None:
        raise HTTPException(502, "The agent's answer could not be read; try again.")
    text = " ".join([o.title, o.recommendation, o.impact, *o.pros, *o.cons])
    bad = _grounded(text, list(by_e.values()))
    executable = o.route_key in [x["key"] for x in routes]
    status = "UNSUPPORTED_FIGURES" if bad else ("PROPOSED" if executable else "DRAFT")
    reason = (f"Figures not found in the evidence: {', '.join(bad)}" if bad else
              None if executable else "No route of this process carries it out: a draft for discussion, not a decision.")
    with store.tx() as cur:
        rank = cur.execute("SELECT coalesce(max(rank), 0) + 1 AS r FROM decision_option WHERE tenant_id=%s AND package_id=%s",
                           (tenant_id, pkg["id"])).fetchone()["r"]
        opt = store.row(cur.execute(
            """INSERT INTO decision_option (tenant_id, package_id, option_key, title, recommendation, pros, cons, impact,
                   required_checks, route_key, next_step, rank, evidence_refs, origin, status, status_reason, created_by)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'alternative',%s,%s,%s) RETURNING *""",
            (tenant_id, pkg["id"], f"alt-{rank}", o.title[:160], o.recommendation[:600], store.j(o.pros[:6]), store.j(o.cons[:6]),
             o.impact[:400], store.j(o.required_checks[:6]), o.route_key if executable else None,
             next((x["next_title"] for x in routes if x["key"] == o.route_key), None), rank,
             [by_e[e]["id"] for e in o.evidence if e in by_e], status, reason, user_id)).fetchone())
        store.event(cur, tenant_id, "alternative_drafted", actor_type="agent", actor_id=f"agent:{AGENT_ID}", on_behalf_of=user_id,
                    correlation_id=items.correlation(), work_item_id=item_id, process_id=it.get("process_id"),
                    payload={"option": opt["id"], "status": status, "ask": ask[:200],
                             "prompt_bundle_hash": bundle.bundle_hash})
    return opt
