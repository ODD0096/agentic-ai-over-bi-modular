"""The post-gate final review: after a person decides a gate, an independent check of exactly what was decided
(Budgeting & FP&A spec v2.0 §G; ADR-FPA-005). Platform code: any module's gates can use it.

A gate is a decision or approval step with ``gate: {id, name, controls, agent, rework}`` in its template. When a
person confirms an approving route, the decision is recorded as always, but the process does not move on yet: the
step goes to ``reviewing`` and a review request is queued (outbox job ``postgate_review``) with the frozen candidate —
the version decided on (a module resolver says what that is: a budget version, a forecast release, a transfer…).

The worker then, in order:
  1. resolves the candidate again; if its hash changed since the decision, the result is ``STALE`` and the gate is
     decided again (GATE-07);
  2. runs the gate's deterministic controls (registered checks, :mod:`gates`), each PASS / FAIL;
  3. asks the review agent (read / verify / propose only) for structured findings citing the evidence it was given;
     findings without a valid citation are kept as unsupported notes and never count;
  4. applies the policy — never the agent's own verdict: a hard control FAIL → ``BLOCKER`` that nobody can override;
     another control FAIL or an agent blocker → ``BLOCKER`` the module's super-approver may override with a reason;
     an agent advisory → ``ADVISORY`` (accept or send back); nothing → ``PASS`` and the route completes.
     An agent that cannot answer (error, timeout) gives ``UNAVAILABLE``: the gate waits and the job is retried; it is
     never read as a pass (GATE-08).

Everything is idempotent by key (one review per request; a retried job finds the finished review), recorded in
append-only tables (``gate_review``, ``gate_resolution``) and in the hash-chained ledger.

Step 03: the review agent is the logical agent ``ff.work.workflow_reviewer``. Its prompt bundle comes from the one
resolver (locked platform policy, ``work/gate_review``, the module's ``gate_final_review``, the organisation's approved
active revision), is pinned on the request in the decision's transaction (``gate_review_request.prompt_pin``) and is
resolved again from exactly those revisions when the review runs. A bundle that cannot be resolved -- or the agent
switched off, or a reader the tool policy refuses -- makes the review ``UNAVAILABLE`` and the outbox retries: never a
silent fallback to another prompt, never a pass (S03-A3-07). A revision revoked for safety is re-pinned, recorded.
"""

from __future__ import annotations

import concurrent.futures
import contextvars
import logging
from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from auto_ontology.server import agents_registry, ai_budget

from . import gates, items, permissions, runtime, store

logger = logging.getLogger(__name__)
POLICY_VERSION = "postgate-1"
AGENT_TIMEOUT_S = 180.0
MIN_REASON = 15
PROMPTS = Path(__file__).parent / "prompts"
FINAL = ("PASS", "ADVISORY", "BLOCKER", "STALE")
LOGICAL_AGENT = "ff.work.workflow_reviewer"
ORIGIN = "post_gate_review"
#: the readers whose evidence the reviewer is given (F#, C#, D1/P1): each must be allowed by the tool policy
READERS = ("work.gate_candidate", "work.control_results", "work.decision_record")
#: per module: who may accept an advisory or override a business finding (the module's super-approver grant)
RESOLVE_PERMISSION = {"budgeting_fpa": "fpa:gate:override:business"}
REOPEN_PERMISSION = {"budgeting_fpa": "fpa:gate:reopen:any"}
ANY_GATE_PERMISSION = {"budgeting_fpa": "fpa:gate:approve:any"}

# a module's candidate resolver: (tenant_id, process) -> {"kind","ref","hash","totals","facts":[{id,label,value}]}
CANDIDATES: dict[str, Callable[[str, dict[str, Any]], dict[str, Any]]] = {}


def register_candidate(module_id: str, fn: Callable[[str, dict[str, Any]], dict[str, Any]]) -> None:
    CANDIDATES[module_id] = fn


# a module's effect when a gate passes (e.g. freeze the approved budget, publish it), inside the same transaction as
# the process moving on: (cur, tenant_id, process, gate_id, review_id, decider) -> None
ON_PASSED: dict[str, Callable[..., None]] = {}


def register_on_passed(module_id: str, fn: Callable[..., None]) -> None:
    ON_PASSED[module_id] = fn


# a module's guard before a person's decision on one of its gates is confirmed (e.g. the target G1: the exact candidate
# hash, independence from the preparers, acknowledged qualifications); it raises an HTTPException to refuse:
# (tenant_id, user_id, process, step, route_key, extras) -> None
DECISION_GUARDS: dict[str, list[Callable[..., None]]] = {}


def register_decision_guard(module_id: str, fn: Callable[..., None]) -> None:
    fns = DECISION_GUARDS.setdefault(module_id, [])
    if fn not in fns:
        fns.append(fn)


def _passed(cur: Any, tenant_id: str, proc: dict[str, Any], gate_id: str, review_id: str | None, decider: str) -> None:
    # a module registers its hook when its provider is imported; a worker process that has not imported it yet would
    # otherwise skip the module's governed transition silently (e.g. the target set never marked approved)
    gates.load_providers()
    fn = ON_PASSED.get(_module_of(proc) or "")
    if fn is not None:
        fn(cur, tenant_id, proc, gate_id, review_id, decider)


# ----------------------------------------------------------------------------------------------- the agent's answer


class Finding(BaseModel):
    severity: Literal["advisory", "blocker"]
    checklist_item: int = Field(ge=1, le=10)
    claim: str = Field(min_length=5, max_length=600)
    evidence_refs: list[str] = Field(default_factory=list)
    recommended_owner_role: str = ""


class ReviewOut(BaseModel):
    summary: str = Field(max_length=800)
    checked: list[int] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)


class ReviewUnavailable(RuntimeError):
    """The review agent could not answer: the gate waits."""


# ----------------------------------------------------------------------------------------------- helpers


def gate_of(step: dict[str, Any]) -> dict[str, Any] | None:
    g = step.get("gate")
    return g if isinstance(g, dict) and g.get("id") else None


def needs_review(step: dict[str, Any], route_key: str) -> bool:
    """A gate's approving routes are reviewed; a route marked ``rework`` (send back, reject) is not."""
    g = gate_of(step)
    if not g or g.get("postgate_review", "required") == "off":
        return False
    r = next((r for r in step.get("routes") or [] if r.get("key") == route_key), {})
    return not r.get("rework")


def rework_target(step: dict[str, Any]) -> str:
    g = gate_of(step) or {}
    if g.get("rework"):
        return str(g["rework"])
    r = next((r for r in step.get("routes") or [] if r.get("rework")), None)
    return str(r["next"]) if r else step["key"]


def _module_of(proc: dict[str, Any]) -> str | None:
    return proc.get("module_id")


def resolve_candidate(tenant_id: str, proc: dict[str, Any]) -> dict[str, Any]:
    """The version a gate decides on. Modules know their artifacts; without a resolver the candidate is the process
    setup and every step's recorded outputs (what people entered)."""
    fn = CANDIDATES.get(_module_of(proc) or "")
    if fn is None and _module_of(proc) == "budgeting_fpa":
        gates.load_providers()  # the FP&A provider registers its resolver when imported
        fn = CANDIDATES.get("budgeting_fpa")
    if fn is not None:
        c = fn(tenant_id, proc)
        if c.get("hash"):
            return c
    outs = store.q("SELECT step_key, iteration, outputs FROM process_step_instance WHERE tenant_id=%s AND process_id=%s "
                   "AND step_type IN ('HUMAN_FORM','HUMAN_REVIEW') ORDER BY started_at, id", (tenant_id, proc["id"]))
    content = {"setup": proc.get("setup") or {}, "inputs": outs}
    facts = [{"id": f"setup.{k}", "label": k, "value": v} for k, v in sorted((proc.get("setup") or {}).items())
             if not str(k).startswith("_")]
    return {"kind": "process_inputs", "ref": proc["id"], "hash": store.sha256(content), "totals": {}, "facts": facts}


def _bundle(tenant_id: str, module_id: str | None, pinned: dict[str, Any] | None = None) -> Any:
    """The reviewer's prompt bundle (Step 03 resolver); raises ``resolver.BundleUnavailable``."""
    from auto_ontology.server.ai_governance import resolver  # noqa: PLC0415

    return resolver.resolve_bundle(tenant_id, LOGICAL_AGENT, module_id=module_id, pinned=pinned)


def _prompt(module_id: str | None, organisation: str = "the organisation") -> tuple[str, str]:
    """The pre-Step-03 file composition (kept for reference and the legacy evals; the runtime uses :func:`_bundle`)."""
    """The platform's review prompt plus the module's own checklist; the version is the hash of the template text
    (before the organisation's name is filled in), so a prompt change gives new reviews a new version."""
    text = (PROMPTS / "gate_review.md").read_text()
    if module_id:
        try:
            from modules._platform import registry  # noqa: PLC0415

            m = registry.get(module_id)
            if m and (m.path / "prompts" / "gate_final_review.md").exists():
                text += "\n\n" + m.prompt("gate_final_review")
        except Exception as exc:  # noqa: BLE001
            logger.info("module review prompt unreadable: %s", exc)
    return text.replace("{organisation}", organisation), "gate_final_review@" + store.sha256(text)[:12]


def _agent_def(module_id: str | None, name: str | None) -> dict[str, Any]:
    if module_id:
        try:
            from modules._platform import registry  # noqa: PLC0415

            m = registry.get(module_id)
            if m and (name or "workflow_review") in m.agents():
                return m.agents()[name or "workflow_review"]
        except Exception as exc:  # noqa: BLE001
            logger.info("module review agent unreadable: %s", exc)
    return {"provider": "openai", "model": "sonnet-cli", "max_tokens": 2500}


def _llm_review(agent: dict[str, Any], system: str, user: str) -> tuple[ReviewOut, dict[str, Any]]:
    from modules._platform.providers import structured  # noqa: PLC0415

    def call() -> Any:
        return structured(agent, [{"role": "system", "content": system}, {"role": "user", "content": user}], ReviewOut)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(contextvars.copy_context().run, call)  # the organisation and agent go with the call
        try:
            out = fut.result(timeout=AGENT_TIMEOUT_S)
        except concurrent.futures.TimeoutError as exc:
            raise ReviewUnavailable(f"The review agent did not answer within {AGENT_TIMEOUT_S:.0f} s.") from exc
        except Exception as exc:  # noqa: BLE001
            raise ReviewUnavailable(f"The review agent failed: {str(exc)[:200]}") from exc
    if out is None:
        raise ReviewUnavailable("The review agent returned no structured answer.")
    return out, {"provider": agent.get("provider", "openai"), "model": agent.get("model")}


#: the agent call; tests replace it (a hallucinated PASS, an advisory, an outage)
AGENT: Callable[[dict[str, Any], str, str], tuple[ReviewOut, dict[str, Any]]] = _llm_review


def policy(controls: list[dict[str, Any]], findings: list[dict[str, Any]], mode: str) -> tuple[str, bool, bool]:
    """(status, next_gate_allowed, overridable) from the controls and the supported findings — never from the
    agent's own summary. After an override the super-approver has taken the business findings and the failing
    business (non-hard) controls on themselves, with a reason: the deterministic controls are re-run independently
    and only a hard one can still block (spec G1 "reviewed override + independent deterministic checks")."""
    hard_fail = any(c["status"] == "FAIL" and c.get("hard") for c in controls)
    soft_fail = any(c["status"] == "FAIL" and not c.get("hard") for c in controls)
    if hard_fail:
        return "BLOCKER", False, False
    if mode == "override":
        return "PASS", True, False
    if soft_fail or any(f["severity"] == "blocker" for f in findings):
        return "BLOCKER", False, True
    if findings:
        return "ADVISORY", False, True
    return "PASS", True, False


# ----------------------------------------------------------------------------------------------- requesting


def request(cur: Any, tenant_id: str, proc: dict[str, Any], st: dict[str, Any], step: dict[str, Any],
            decision: dict[str, Any], route_key: str, cid: str, *, mode: str = "decision",
            resolution_id: str | None = None) -> dict[str, Any]:
    """Queue the review of a gate decision (inside the decision's transaction): the step waits in ``reviewing``."""
    g = gate_of(step) or {}
    cand = resolve_candidate(tenant_id, proc)
    from auto_ontology.server.ai_governance import resolver  # noqa: PLC0415

    try:  # pinned in the decision's transaction: the review runs on the bundle current when the person decided
        b = _bundle(tenant_id, _module_of(proc))
        pin, prompt_version = b.pin(ORIGIN), b.version_label("gate_final_review")
    except resolver.BundleUnavailable:  # resolved (fail closed) when the review runs
        pin, prompt_version = None, "gate_final_review@unpinned"
    key = f"{proc['id']}:{st['id']}:{decision['id']}:{POLICY_VERSION}:{mode}:{resolution_id or '-'}"
    prior = cur.execute("SELECT * FROM gate_review_request WHERE tenant_id=%s AND idempotency_key=%s",
                        (tenant_id, key)).fetchone()
    if prior:
        return store.row(prior)
    req = store.row(cur.execute(
        """INSERT INTO gate_review_request (tenant_id, process_id, step_instance_id, decision_id, gate_id, gate_name,
               route_key, mode, resolution_id, candidate, candidate_hash, policy_version, prompt_version,
               idempotency_key, prompt_bundle_hash, prompt_pin)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (tenant_id, proc["id"], st["id"], decision["id"], g.get("id"), g.get("name") or step.get("title") or g.get("id"),
         route_key, mode, resolution_id, store.j(cand), cand["hash"], POLICY_VERSION, prompt_version, key,
         (pin or {}).get("bundle_hash"), store.j(pin) if pin else None)).fetchone())
    cur.execute("UPDATE process_step_instance SET status='reviewing', route_taken=%s, outputs=%s, version=version+1 "
                "WHERE tenant_id=%s AND id=%s",
                (route_key, store.j({"decision": decision["id"], "route": route_key, "by": decision["actor_id"],
                                     "review_request": req["id"]}), tenant_id, st["id"]))
    cur.execute("INSERT INTO work_outbox (tenant_id, event_type, payload, idempotency_key) VALUES (%s,'postgate_review',%s,%s) "
                "ON CONFLICT (idempotency_key) DO NOTHING",
                (tenant_id, store.j({"request_id": req["id"]}), f"postgate:{req['id']}"))
    store.event(cur, tenant_id, "gate_review_requested", actor_type="system", actor_id="system:postgate",
                correlation_id=cid, process_id=proc["id"], decision_id=decision["id"],
                payload={"gate": g.get("id"), "route": route_key, "mode": mode, "request": req["id"],
                         "candidate": {k: cand.get(k) for k in ("kind", "ref", "hash")},
                         "agent": LOGICAL_AGENT, "prompt_bundle_hash": (pin or {}).get("bundle_hash")},
                policy_version=POLICY_VERSION, template_version_id=proc["template_version_id"])
    return req


# ----------------------------------------------------------------------------------------------- the worker


def _evidence(cand: dict[str, Any], decision: dict[str, Any], controls: list[dict[str, Any]],
              proc: dict[str, Any]) -> list[dict[str, str]]:
    ev = [{"ref": f"F{i + 1}", "kind": "candidate", "text": f"{f.get('label')}: {f.get('value')}"}
          for i, f in enumerate(cand.get("facts") or [])]
    ev += [{"ref": f"C{i + 1}", "kind": "control", "text": f"{c['label']}: {c['status']} — {c['detail']}"}
           for i, c in enumerate(controls)]
    ev.append({"ref": "D1", "kind": "decision",
               "text": f"Route '{decision.get('route_key')}' confirmed with the rationale: {decision.get('rationale')}"})
    ev.append({"ref": "P1", "kind": "process", "text": f"Process '{proc['title']}' ({proc['id']})"})
    return ev


def run(tenant_id: str, request_id: str) -> None:
    """One review request, idempotently (the outbox may deliver it more than once)."""
    req = store.q("SELECT * FROM gate_review_request WHERE tenant_id=%s AND id=%s", (tenant_id, request_id), one=True)
    if not req or req["status"] in ("done", "stale", "superseded"):
        return
    done = store.q("SELECT * FROM gate_review WHERE tenant_id=%s AND idempotency_key=%s",
                   (tenant_id, f"{req['id']}:final"), one=True)
    if done:
        store.q("UPDATE gate_review_request SET status='done', result_id=%s, updated_at=now() WHERE tenant_id=%s AND id=%s",
                (done["id"], tenant_id, req["id"]))
        return
    with store.tx() as cur:
        proc, defn = runtime._proc(cur, tenant_id, req["process_id"])
        st = store.row(cur.execute("SELECT * FROM process_step_instance WHERE tenant_id=%s AND id=%s",
                                   (tenant_id, req["step_instance_id"])).fetchone())
    if not st or st["status"] != "reviewing":
        store.q("UPDATE gate_review_request SET status='superseded', updated_at=now() WHERE tenant_id=%s AND id=%s",
                (tenant_id, req["id"]))
        return
    step = runtime._step_def(defn, st["step_key"])
    g = gate_of(step) or {}
    decision = store.q("SELECT * FROM decision_record WHERE tenant_id=%s AND id=%s", (tenant_id, req["decision_id"]),
                       one=True)
    store.q("UPDATE gate_review_request SET status='running', attempts=attempts+1, updated_at=now() "
            "WHERE tenant_id=%s AND id=%s", (tenant_id, req["id"]))

    # 1. the exact version: unchanged since the decision?
    now_cand = resolve_candidate(tenant_id, proc)
    if now_cand["hash"] != req["candidate_hash"]:
        _stale(tenant_id, req, proc, defn, st, step, now_cand)
        return

    # 2. the deterministic controls, independently of any model
    ctx = gates.Ctx(tenant_id, proc, None, candidate=req["candidate"], decision=decision)
    controls: list[dict[str, Any]] = []
    with store.tx() as cur:
        for spec in g.get("controls") or []:
            r = gates.run(cur, ctx, spec, "gate_review_request", req["id"])
            hard = bool(r.get("hard")) or (r["name"] in (g.get("hard_controls") or []))
            controls.append({"control_id": r["name"], "label": r["label"], "hard": hard, "detail": r["detail"],
                             "status": "PASS" if r["ok"] else "FAIL", "evidence_ref": r["receipt_id"]})

    # 3. the review agent: structured findings, each citing what it was given
    from auto_ontology.server import tenancy  # noqa: PLC0415

    org = getattr(tenancy._load(tenant_id), "display_name", None) or "the organisation"
    try:
        bundle = _governed(tenant_id, req, proc)
    except ReviewUnavailable as exc:
        _unavailable(tenant_id, req, proc, str(exc), controls)
        raise  # the outbox retries with backoff; the gate waits — never a pass, never another prompt
    system, prompt_version = bundle.text(organisation=org), bundle.version_label("gate_final_review")
    ev = _evidence(req["candidate"], decision or {}, controls, proc)
    user = store.j({"gate": {"id": g.get("id"), "name": req["gate_name"], "mode": req["mode"]},
                    "candidate": {k: req["candidate"].get(k) for k in ("kind", "ref", "hash", "totals")},
                    "evidence": ev})
    try:
        with ai_budget.for_tenant(tenant_id, "work", subject=("process", str(proc["id"]))), \
                agents_registry.acting(pin=bundle.pin(ORIGIN)):
            out, trace = AGENT(_agent_def(_module_of(proc), g.get("agent")), system, user)
    except ReviewUnavailable as exc:
        _unavailable(tenant_id, req, proc, str(exc), controls)
        raise  # the outbox retries with backoff; after its last attempt an incident is raised
    supported, unsupported = split_findings(out.findings, {e["ref"] for e in ev})

    # 4. the policy decides, then the process moves on — or waits for a person
    status, allowed, overridable = policy(controls, supported, req["mode"])
    cid = items.correlation()
    with store.tx() as cur:
        st2 = store.row(cur.execute("SELECT * FROM process_step_instance WHERE tenant_id=%s AND id=%s FOR UPDATE",
                                    (tenant_id, st["id"])).fetchone())
        if st2["status"] != "reviewing":
            cur.execute("UPDATE gate_review_request SET status='superseded', updated_at=now() WHERE tenant_id=%s AND id=%s",
                        (tenant_id, req["id"]))
            return
        rv = store.row(cur.execute(
            """INSERT INTO gate_review (tenant_id, request_id, process_id, step_instance_id, decision_id, gate_id, mode,
                   candidate_hash, policy_version, prompt_version, status, controls, findings, unsupported,
                   next_gate_allowed, overridable, summary, model_trace, idempotency_key, prompt_bundle_hash)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, req["id"], proc["id"], st["id"], req["decision_id"], req["gate_id"], req["mode"],
             req["candidate_hash"], POLICY_VERSION, prompt_version, status, store.j(controls), store.j(supported),
             store.j(unsupported), allowed, overridable, out.summary[:800],
             store.j({**trace, "checked": out.checked, "evidence_count": len(ev), "agent": LOGICAL_AGENT,
                      "prompt_revisions": bundle.revisions()}), f"{req['id']}:final", bundle.bundle_hash)).fetchone())
        cur.execute("UPDATE gate_review_request SET status='done', result_id=%s, updated_at=now() WHERE tenant_id=%s AND id=%s",
                    (rv["id"], tenant_id, req["id"]))
        store.event(cur, tenant_id, "gate_reviewed", actor_type="agent", actor_id="agent:postgate_review",
                    correlation_id=cid, process_id=proc["id"], decision_id=req["decision_id"], after_state=status,
                    payload={"gate": req["gate_id"], "review": rv["id"], "status": status, "next_gate_allowed": allowed,
                             "controls": [{k: c[k] for k in ("control_id", "status", "hard")} for c in controls],
                             "findings": len(supported), "unsupported": len(unsupported),
                             "candidate_hash": req["candidate_hash"]},
                    policy_version=POLICY_VERSION, template_version_id=proc["template_version_id"])
        if allowed:
            _passed(cur, tenant_id, proc, req["gate_id"], rv["id"], decision["actor_id"])
            runtime.complete_route(cur, tenant_id, proc, defn, st2, req["route_key"],
                                   {**(st2.get("outputs") or {}), "review": rv["id"], "review_status": status},
                                   decision["actor_id"], cid)
        else:
            _needs_person(cur, tenant_id, proc, st2, step, rv, decision, cid)
    runtime.wake()


def split_findings(findings: list[Finding], refs: set[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(supported, unsupported): a finding counts only when every ref it cites is in the evidence it was given."""
    supported, unsupported = [], []
    for f in findings:
        d = f.model_dump()
        d["fingerprint"] = store.sha256(f"{d['checklist_item']}|{d['claim'].strip().lower()}")[:16]
        (supported if d["evidence_refs"] and set(d["evidence_refs"]) <= refs else unsupported).append(d)
    return supported, unsupported


def _governed(tenant_id: str, req: dict[str, Any], proc: dict[str, Any]) -> Any:
    """The review's pinned bundle after the organisation's switch and the tool policy; :class:`ReviewUnavailable`
    when any of them cannot be settled (fail closed)."""
    from auto_ontology.server.ai_governance import policy, resolver, revisions  # noqa: PLC0415

    try:
        if not revisions.agent_enabled(tenant_id, LOGICAL_AGENT):
            raise ReviewUnavailable("AGENT_DISABLED: the workflow reviewer is switched off for the organisation; "
                                    "the gate waits.")
    except ReviewUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ReviewUnavailable(f"PROMPT_BUNDLE_UNAVAILABLE: the agent registry could not be read "
                                f"({type(exc).__name__}).") from exc
    for t in READERS:
        d = policy.decide(LOGICAL_AGENT, ORIGIN, t, policy.Scope(tenant_id))
        if not d.allowed:
            policy.record_denial(tenant_id, LOGICAL_AGENT, ORIGIN, d)
            raise ReviewUnavailable(f"TOOL_DENIED: {d.reason}")
    pin = req.get("prompt_pin")
    try:
        try:
            b = _bundle(tenant_id, _module_of(proc), pinned=pin) if pin else _bundle(tenant_id, _module_of(proc))
        except resolver.BundleRevoked as exc:
            b = _bundle(tenant_id, _module_of(proc))
            with store.tx() as cur:
                store.event(cur, tenant_id, "gate_review_repinned", actor_type="system", actor_id="system:prompt_policy",
                            correlation_id=items.correlation(), process_id=proc["id"], decision_id=req["decision_id"],
                            reason=str(exc)[:300], payload={"request": req["id"], "from": (pin or {}).get("bundle_hash"),
                                                            "to": b.bundle_hash},
                            policy_version=POLICY_VERSION, template_version_id=proc["template_version_id"])
            pin = None
    except resolver.BundleUnavailable as exc:
        raise ReviewUnavailable(f"{exc.code}: {exc}") from exc
    if not pin:
        store.q("UPDATE gate_review_request SET prompt_bundle_hash=%s, prompt_pin=%s, prompt_version=%s, updated_at=now() "
                "WHERE tenant_id=%s AND id=%s", (b.bundle_hash, store.j(b.pin(ORIGIN)),
                                                 b.version_label("gate_final_review"), tenant_id, req["id"]))
    return b


def _stale(tenant_id: str, req: dict[str, Any], proc: dict[str, Any], defn: dict[str, Any], st: dict[str, Any],
           step: dict[str, Any], now_cand: dict[str, Any]) -> None:
    """The candidate changed between the decision and the review: the gate is decided again on the new version."""
    cid = items.correlation()
    with store.tx() as cur:
        rv = store.row(cur.execute(
            """INSERT INTO gate_review (tenant_id, request_id, process_id, step_instance_id, decision_id, gate_id, mode,
                   candidate_hash, policy_version, prompt_version, status, controls, findings, next_gate_allowed,
                   overridable, summary, idempotency_key)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'STALE','[]','[]',false,false,%s,%s)
               ON CONFLICT (tenant_id, idempotency_key) DO NOTHING RETURNING *""",
            (tenant_id, req["id"], proc["id"], st["id"], req["decision_id"], req["gate_id"], req["mode"],
             req["candidate_hash"], POLICY_VERSION, req["prompt_version"],
             f"The version decided on ({req['candidate_hash'][:12]}) changed to {now_cand['hash'][:12]} before the "
             "review: the gate is decided again on the new version.", f"{req['id']}:final")).fetchone())
        cur.execute("UPDATE gate_review_request SET status='stale', result_id=%s, updated_at=now() WHERE tenant_id=%s AND id=%s",
                    ((rv or {}).get("id"), tenant_id, req["id"]))
        cur.execute("UPDATE process_step_instance SET status='superseded', completed_at=now(), version=version+1 "
                    "WHERE tenant_id=%s AND id=%s AND status='reviewing'", (tenant_id, st["id"]))
        store.event(cur, tenant_id, "gate_review_stale", actor_type="system", actor_id="system:postgate",
                    correlation_id=cid, process_id=proc["id"], decision_id=req["decision_id"],
                    payload={"gate": req["gate_id"], "decided_hash": req["candidate_hash"], "now_hash": now_cand["hash"]},
                    policy_version=POLICY_VERSION, template_version_id=proc["template_version_id"])
        proc2, defn2 = runtime._proc(cur, tenant_id, proc["id"])
        runtime._enter(cur, tenant_id, proc2, defn2, st["step_key"], cid, ("system", "system:postgate"))
    runtime.wake()


def _unavailable(tenant_id: str, req: dict[str, Any], proc: dict[str, Any], why: str,
                 controls: list[dict[str, Any]]) -> None:
    with store.tx() as cur:
        n = cur.execute("SELECT attempts FROM gate_review_request WHERE tenant_id=%s AND id=%s",
                        (tenant_id, req["id"])).fetchone()["attempts"]
        cur.execute(
            """INSERT INTO gate_review (tenant_id, request_id, process_id, step_instance_id, decision_id, gate_id, mode,
                   candidate_hash, policy_version, prompt_version, status, controls, findings, next_gate_allowed,
                   overridable, summary, idempotency_key, prompt_bundle_hash)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'UNAVAILABLE',%s,'[]',false,false,%s,%s,%s)
               ON CONFLICT (tenant_id, idempotency_key) DO NOTHING""",
            (tenant_id, req["id"], proc["id"], req["step_instance_id"], req["decision_id"], req["gate_id"], req["mode"],
             req["candidate_hash"], POLICY_VERSION, req["prompt_version"], store.j(controls), why[:800],
             f"{req['id']}:unavailable:{n}", req.get("prompt_bundle_hash")))
        cur.execute("UPDATE gate_review_request SET status='unavailable', updated_at=now() WHERE tenant_id=%s AND id=%s",
                    (tenant_id, req["id"]))
        store.event(cur, tenant_id, "gate_review_unavailable", actor_type="system", actor_id="system:postgate",
                    correlation_id=items.correlation(), process_id=proc["id"], decision_id=req["decision_id"],
                    reason=why[:300], payload={"gate": req["gate_id"], "attempt": n},
                    policy_version=POLICY_VERSION, template_version_id=proc["template_version_id"])


def _resolvers(tenant_id: str, module_id: str | None) -> list[str]:
    perm = RESOLVE_PERMISSION.get(module_id or "")
    if not perm:
        return []
    return [r["user_id"] for r in store.q("SELECT DISTINCT user_id FROM work_role WHERE tenant_id=%s", (tenant_id,))
            if perm in permissions.permissions_of(tenant_id, r["user_id"])]


def _needs_person(cur: Any, tenant_id: str, proc: dict[str, Any], st: dict[str, Any], step: dict[str, Any],
                  rv: dict[str, Any], decision: dict[str, Any], cid: str) -> None:
    """An advisory or a blocker: the super-approver is told; a blocker also gives the decider a rework task."""
    label = {"ADVISORY": "advisory finding", "BLOCKER": "blocking finding"}[rv["status"]]
    for p in _resolvers(tenant_id, _module_of(proc)):
        items.notify(cur, tenant_id, p, None, "postgate",
                     f"Final agent review of {rv['gate_id']} in '{proc['title']}': {label} — accept, override or send back.",
                     f"postgate:{rv['id']}:{p}")
    if rv["status"] == "BLOCKER":
        first = (rv["findings"] or [{}])[0].get("claim") if rv["findings"] else next(
            (c["label"] for c in rv["controls"] if c["status"] == "FAIL"), "A control failed")
        it = store.row(cur.execute(
            """INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, process_id, state,
                   priority, human_owner_id, created_by, source_system, source_id, impact)
               VALUES (%s,'task',%s,%s,%s,%s,%s,'READY',3,%s,'system:postgate','postgate',%s,%s) RETURNING *""",
            (tenant_id, f"Rework after {rv['gate_id']}: {str(first)[:120]}", rv["summary"][:1000], proc.get("module_id"),
             proc["project_id"], proc["id"], decision["actor_id"], rv["id"], store.j({"review": rv["id"]}))).fetchone())
        cur.execute("INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by) "
                    "VALUES (%s,%s,'human',%s,'accountable','system:postgate')", (tenant_id, it["id"], decision["actor_id"]))
        items.notify(cur, tenant_id, decision["actor_id"], it["id"], "assigned", f"New in your work: {it['title']}",
                     f"assigned:{it['id']}:{decision['actor_id']}")


# ----------------------------------------------------------------------------------------------- people resolving


def _latest_review(tenant_id: str, request_id: str) -> dict[str, Any] | None:
    return store.q("SELECT * FROM gate_review WHERE tenant_id=%s AND request_id=%s ORDER BY created_at DESC, id DESC "
                   "LIMIT 1", (tenant_id, request_id), one=True)


def resolve(tenant_id: str, user_id: str, request_id: str, action: str, reason: str, idempotency_key: str) -> dict[str, Any]:
    """A person acts on a review: ``accept_advisory``, ``override_business`` (super-approver, with a reason; never a
    hard control), ``send_back`` (rework), ``retry`` (an unavailable review). Append-only, idempotent."""
    if action not in ("accept_advisory", "override_business", "send_back", "retry"):
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": f"Unknown action {action}."})
    key = (idempotency_key or "").strip()
    if not 8 <= len(key) <= 120:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "An idempotency key of 8 to 120 characters."})
    prior = store.q("SELECT * FROM gate_resolution WHERE tenant_id=%s AND idempotency_key=%s", (tenant_id, key), one=True)
    if prior:
        if prior["actor_id"] != user_id or prior["request_id"] != request_id:
            raise HTTPException(409, "This idempotency key was used for another action.")
        return {"resolution": prior, "replayed": True}
    reason = (reason or "").strip()
    if len(reason) < MIN_REASON:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": f"Give a reason of at least {MIN_REASON} characters."})
    req = store.q("SELECT * FROM gate_review_request WHERE tenant_id=%s AND id=%s", (tenant_id, request_id), one=True)
    if not req:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No such review."})
    proc = runtime.get_process(tenant_id, user_id, req["process_id"])
    module_id = None
    with store.tx() as cur:
        _, defn = runtime._proc(cur, tenant_id, proc["id"])
        module_id = defn.get("module_id")
    perms = permissions.permissions_of(tenant_id, user_id)
    super_ok = RESOLVE_PERMISSION.get(module_id or "") in perms
    decider = (store.q("SELECT actor_id FROM decision_record WHERE tenant_id=%s AND id=%s", (tenant_id, req["decision_id"]),
                       one=True) or {}).get("actor_id")
    rv = _latest_review(tenant_id, request_id)
    status = (rv or {}).get("status")
    if action in ("accept_advisory", "override_business") and not super_ok:
        raise HTTPException(403, {"code": "ACCESS_DENIED",
                                  "message": "Only the module's super-approver (FP&A Head) accepts or overrides a finding."})
    if action == "send_back" and not (super_ok or user_id == decider):
        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": "The decider or the FP&A Head sends a gate back."})
    if action == "retry" and not (super_ok or user_id == decider or "work:admin" in perms):
        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": "You may not retry this review."})
    if action == "accept_advisory" and status != "ADVISORY":
        raise HTTPException(409, {"code": "REVIEW_PENDING", "message": f"The review is {status or 'not finished'}, not advisory."})
    if action == "override_business":
        if status != "BLOCKER":
            raise HTTPException(409, {"code": "REVIEW_PENDING", "message": f"The review is {status or 'not finished'}."})
        if not rv["overridable"]:
            raise HTTPException(422, {"code": "HARD_CONTROL_FAILED",
                                      "message": "A hard control failed: no one overrides it. Fix the data and decide again.",
                                      "controls": [c for c in rv["controls"] if c["status"] == "FAIL" and c.get("hard")]})
    if action == "retry" and req["status"] not in ("unavailable",):
        raise HTTPException(409, {"code": "REVIEW_PENDING", "message": "Only an unavailable review is retried."})
    if action == "send_back" and req["status"] in ("superseded",):
        raise HTTPException(409, {"code": "STALE_VERSION", "message": "This review was superseded."})
    if action in ("accept_advisory", "override_business") and req["status"] != "done":
        raise HTTPException(409, {"code": "REVIEW_PENDING", "message": "The review is not finished."})
    cid = items.correlation()
    roles = sorted(permissions.roles_of(tenant_id, user_id))
    with store.tx() as cur:
        p2, defn = runtime._proc(cur, tenant_id, proc["id"])
        st = store.row(cur.execute("SELECT * FROM process_step_instance WHERE tenant_id=%s AND id=%s FOR UPDATE",
                                   (tenant_id, req["step_instance_id"])).fetchone())
        if not st or st["status"] != "reviewing":
            raise HTTPException(409, {"code": "STALE_VERSION", "message": "The gate moved on since you opened it."})
        step = runtime._step_def(defn, st["step_key"])
        res = store.row(cur.execute(
            """INSERT INTO gate_resolution (tenant_id, review_id, request_id, process_id, action, reason, actor_id,
                   actor_roles, outcome, idempotency_key) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, (rv or {}).get("id"), request_id, proc["id"], action, reason, user_id, roles,
             store.j({"review_status": status, "candidate_hash": req["candidate_hash"]}), key)).fetchone())
        store.event(cur, tenant_id, "gate_resolution", actor_type="human", actor_id=user_id, correlation_id=cid,
                    process_id=proc["id"], decision_id=req["decision_id"], reason=reason,
                    payload={"action": action, "gate": req["gate_id"], "review": (rv or {}).get("id"),
                             "resolution": res["id"], "candidate_hash": req["candidate_hash"]},
                    policy_version=POLICY_VERSION, template_version_id=p2["template_version_id"])
        decision = store.row(cur.execute("SELECT * FROM decision_record WHERE tenant_id=%s AND id=%s",
                                         (tenant_id, req["decision_id"])).fetchone())
        if action == "accept_advisory":
            _passed(cur, tenant_id, p2, req["gate_id"], rv["id"], decision["actor_id"])
            runtime.complete_route(cur, tenant_id, p2, defn, st, req["route_key"],
                                   {**(st.get("outputs") or {}), "review": rv["id"], "review_status": "ADVISORY_ACCEPTED",
                                    "accepted_by": user_id}, decision["actor_id"], cid)
        elif action == "override_business":
            cur.execute("UPDATE process_step_instance SET status='superseded', version=version+1 WHERE tenant_id=%s AND id=%s",
                        (tenant_id, st["id"]))
            new_st = store.row(cur.execute(
                """INSERT INTO process_step_instance (tenant_id, process_id, step_key, step_type, iteration, status,
                       outputs, route_taken) SELECT tenant_id, process_id, step_key, step_type,
                       (SELECT max(iteration) + 1 FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key=%s),
                       'reviewing', outputs, route_taken FROM process_step_instance WHERE tenant_id=%s AND id=%s RETURNING *""",
                (tenant_id, proc["id"], st["step_key"], tenant_id, st["id"])).fetchone())
            request(cur, tenant_id, p2, new_st, step, decision, req["route_key"], cid, mode="override",
                    resolution_id=res["id"])
        elif action == "send_back":
            cur.execute("UPDATE process_step_instance SET status='superseded', completed_at=now(), version=version+1 "
                        "WHERE tenant_id=%s AND id=%s", (tenant_id, st["id"]))
            cur.execute("UPDATE gate_review_request SET status='superseded', updated_at=now() WHERE tenant_id=%s AND id=%s "
                        "AND status NOT IN ('done','stale')", (tenant_id, request_id))
            runtime._enter(cur, tenant_id, p2, defn, rework_target(step), cid, ("human", user_id))
        elif action == "retry":
            cur.execute("UPDATE gate_review_request SET status='queued', updated_at=now() WHERE tenant_id=%s AND id=%s",
                        (tenant_id, request_id))
            cur.execute("INSERT INTO work_outbox (tenant_id, event_type, payload, idempotency_key) "
                        "VALUES (%s,'postgate_review',%s,%s) ON CONFLICT (idempotency_key) DO NOTHING",
                        (tenant_id, store.j({"request_id": request_id}), f"postgate:{request_id}:retry:{res['id']}"))
    runtime.wake()
    return {"resolution": res, "replayed": False}


def reopen(tenant_id: str, user_id: str, process_id: str, step_key: str, reason: str, idempotency_key: str) -> dict[str, Any]:
    """The super-approver reopens a gate that already passed: what is open now is superseded, the gate's rework step
    starts again as a new draft. Nothing earlier changes (the records are append-only)."""
    proc = runtime.get_process(tenant_id, user_id, process_id)
    with store.tx() as cur:
        _, defn = runtime._proc(cur, tenant_id, process_id)
    if REOPEN_PERMISSION.get(defn.get("module_id") or "") not in permissions.permissions_of(tenant_id, user_id):
        raise HTTPException(403, {"code": "ACCESS_DENIED", "message": "Only the FP&A Head reopens a gate."})
    reason = (reason or "").strip()
    if len(reason) < MIN_REASON:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": f"Give a reason of at least {MIN_REASON} characters."})
    key = (idempotency_key or "").strip()
    if not 8 <= len(key) <= 120:
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "An idempotency key of 8 to 120 characters."})
    prior = store.q("SELECT * FROM gate_resolution WHERE tenant_id=%s AND idempotency_key=%s", (tenant_id, key), one=True)
    if prior:
        return {"resolution": prior, "replayed": True}
    step = runtime._step_def(defn, step_key)
    if not gate_of(step):
        raise HTTPException(422, {"code": "MISSING_INPUT", "message": "That step is not a gate."})
    last = store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key=%s "
                   "ORDER BY iteration DESC LIMIT 1", (tenant_id, process_id, step_key), one=True)
    if not last or last["status"] != "completed":
        raise HTTPException(409, {"code": "REVIEW_PENDING", "message": "Only a gate that was passed is reopened."})
    req = store.q("SELECT * FROM gate_review_request WHERE tenant_id=%s AND process_id=%s AND gate_id=%s "
                  "ORDER BY created_at DESC LIMIT 1", (tenant_id, process_id, step["gate"]["id"]), one=True)
    cid = items.correlation()
    with store.tx() as cur:
        p2, defn = runtime._proc(cur, tenant_id, process_id)
        open_steps = cur.execute("SELECT id FROM process_step_instance WHERE tenant_id=%s AND process_id=%s "
                                 "AND status IN ('active','waiting','reviewing')", (tenant_id, process_id)).fetchall()
        for s in open_steps:
            cur.execute("UPDATE process_step_instance SET status='superseded', completed_at=now(), version=version+1 "
                        "WHERE tenant_id=%s AND id=%s", (tenant_id, s["id"]))
            for it in cur.execute("SELECT id FROM work_item WHERE tenant_id=%s AND step_instance_id=%s "
                                  "AND state NOT IN ('COMPLETED','CANCELED')", (tenant_id, s["id"])).fetchall():
                items._bump(cur, tenant_id, it["id"], {"state": "CANCELED"})
        cur.execute("UPDATE gate_review_request SET status='superseded', updated_at=now() WHERE tenant_id=%s "
                    "AND process_id=%s AND status IN ('queued','running','unavailable')", (tenant_id, process_id))
        if p2["status"] != "running":
            cur.execute("UPDATE process_instance SET status='running', completed_at=NULL, version=version+1 "
                        "WHERE tenant_id=%s AND id=%s", (tenant_id, process_id))
            p2["status"] = "running"
        res = store.row(cur.execute(
            """INSERT INTO gate_resolution (tenant_id, review_id, request_id, process_id, action, reason, actor_id,
                   actor_roles, outcome, idempotency_key) VALUES (%s,NULL,%s,%s,'reopen',%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, (req or {}).get("id") or f"reopen:{last['id']}", process_id, reason, user_id,
             sorted(permissions.roles_of(tenant_id, user_id)),
             store.j({"gate": step["gate"]["id"], "previous_step": last["id"], "superseded": [s["id"] for s in open_steps]}),
             key)).fetchone())
        store.event(cur, tenant_id, "gate_reopened", actor_type="human", actor_id=user_id, correlation_id=cid,
                    process_id=process_id, reason=reason,
                    payload={"gate": step["gate"]["id"], "resolution": res["id"], "previous_step": last["id"]},
                    policy_version=POLICY_VERSION, template_version_id=p2["template_version_id"])
        runtime._enter(cur, tenant_id, p2, defn, rework_target(step), cid, ("human", user_id))
    runtime.wake()
    return {"resolution": res, "replayed": False, "proc": proc["id"]}


# ----------------------------------------------------------------------------------------------- views


def for_process(tenant_id: str, process_id: str) -> list[dict[str, Any]]:
    """Every review request of a process with its latest result and resolutions (newest first)."""
    from . import items  # noqa: PLC0415 — labels only

    reqs = store.q("SELECT * FROM gate_review_request WHERE tenant_id=%s AND process_id=%s ORDER BY created_at DESC, id DESC",
                   (tenant_id, process_id))
    try:
        names = {k: v["name"] for k, v in items.people(tenant_id).items()}
    except Exception:  # noqa: BLE001 — a missing directory never hides a review
        names = {}

    def named(x: dict[str, Any] | None) -> dict[str, Any] | None:
        return {**x, "actor_name": names.get(x["actor_id"])} if x else None

    out = []
    for r in reqs:
        rv = _latest_review(tenant_id, r["id"])
        res = store.q("SELECT id, action, reason, actor_id, created_at FROM gate_resolution WHERE tenant_id=%s "
                      "AND request_id=%s ORDER BY created_at", (tenant_id, r["id"]))
        # a review the Head's override asked for carries that override (who, why), recorded on the earlier review
        origin = store.q("SELECT id, action, reason, actor_id, created_at FROM gate_resolution WHERE tenant_id=%s AND id=%s",
                         (tenant_id, r["resolution_id"]), one=True) if r.get("resolution_id") else None
        out.append({**{k: r[k] for k in ("id", "step_instance_id", "decision_id", "gate_id", "gate_name", "route_key",
                                         "mode", "candidate_hash", "status", "attempts", "created_at",
                                         "policy_version", "prompt_version", "prompt_bundle_hash")},
                    "candidate": {k: (r["candidate"] or {}).get(k) for k in ("kind", "ref", "hash", "totals")},
                    "review": rv, "resolutions": [named(x) for x in res], "requested_by": named(origin)})
    return out


def label(req: dict[str, Any]) -> str:
    """The compact line a card or a step shows: ``Passed``, ``1 advisory``, ``Blocked``, ``Running``…"""
    rv = req.get("review") or {}
    s = req["status"]
    if s in ("queued", "running"):
        return "Final agent review · Running"
    if s == "unavailable":
        return "Final agent review · Unavailable (retrying)"
    if s == "stale":
        return "Final agent review · Stale: decide again"
    if s == "superseded":
        return "Final agent review · Superseded"
    st = rv.get("status")
    if st == "PASS":
        return "Final agent review · Passed"
    if st == "ADVISORY":
        n = len(rv.get("findings") or [])
        return f"Final agent review · {n} advisor{'y' if n == 1 else 'ies'}"
    if st == "BLOCKER":
        return "Final agent review · Blocked"
    return "Final agent review"
