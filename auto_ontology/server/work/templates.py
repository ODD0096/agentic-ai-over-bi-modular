"""Process templates: typed definitions, validated on the server, published as immutable versions (spec §7, §13;
ADR-WORK-001, -004).

A definition is JSON (YAML in a module's ``processes/`` folder): ``id``, ``title``, ``module_id``, who may start it
(``startable_by``), an optional setup form, and ``steps``. Each step has a ``key`` and a ``type`` from
:data:`SUPPORTED`, and says where it goes (``next``, ``routes``, ``on_success``/``on_failure``), who does it
(``assignee``: a role, the starter, or a setup field holding a person; ``exclude`` for segregation of duties), its
form, its gates and checks (registered names from :mod:`gates`), and for a human decision whether the agent prepares it.

Publishing validates the whole graph (:func:`validate`) and refuses a template that has an unknown or unsupported
step, a missing target, a step from which no END can be reached, a loop that only system steps drive, an unknown
role or check, or a form the server cannot check (AC-30, AC-50). A published version never changes (trigger); a
running process keeps the version it started with (AC-16).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import yaml
from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import forms, gates, items, permissions, policies, store

SUPPORTED = ("START", "END", "HUMAN_FORM", "HUMAN_REVIEW", "HUMAN_DECISION", "HUMAN_APPROVAL", "AGENT_PREPARE",
             "SYSTEM_VALIDATE", "GATE")
LATER = ("HUMAN_GRID", "SYSTEM_ACTION", "PARALLEL_SPLIT", "JOIN", "TIMER", "WAIT_EVENT", "SUBPROCESS", "PUBLISH")
HUMAN = ("HUMAN_FORM", "HUMAN_REVIEW", "HUMAN_DECISION", "HUMAN_APPROVAL")
ITEM_TYPE = {"HUMAN_FORM": "form", "HUMAN_REVIEW": "review", "HUMAN_DECISION": "decision", "HUMAN_APPROVAL": "approval"}
EXCLUDES = ("started_by", "submitters", "deciders")
STEP_LABEL = {"START": "Start", "END": "End", "HUMAN_FORM": "Form", "HUMAN_REVIEW": "Review",
              "HUMAN_DECISION": "Decision", "HUMAN_APPROVAL": "Approval", "AGENT_PREPARE": "Agent preparation",
              "SYSTEM_VALIDATE": "System validation", "GATE": "Gate"}
MAX_ITERATIONS = 5
MODULES = Path(__file__).resolve().parents[3] / "modules"


# ----------------------------------------------------------------------------------------------- validation


def targets(step: dict[str, Any]) -> list[str]:
    """Every step this step can go to."""
    out = [step.get(k) for k in ("next", "on_success", "on_failure") if step.get(k)]
    out += [r.get("next") for r in step.get("routes") or [] if isinstance(r, dict) and r.get("next")]
    return [str(t) for t in out]


def _form_of(step_or_def: dict[str, Any]) -> dict[str, Any] | None:
    f = step_or_def.get("form")
    return f if isinstance(f, dict) else None


def validate(defn: Any, tenant: tenancy.Tenant | None = None) -> dict[str, Any]:
    """The validation report of a definition: errors (publication is refused), warnings, and its hash."""
    errs: list[str] = []
    warns: list[str] = []
    if not isinstance(defn, dict):
        return {"ok": False, "errors": ["A definition is an object."], "warnings": [], "hash": None}
    for k in ("id", "title", "module_id", "steps"):
        if not defn.get(k):
            errs.append(f"The template needs '{k}'.")
    steps = defn.get("steps") or []
    if not isinstance(steps, list):
        return {"ok": False, "errors": ["'steps' is a list."], "warnings": [], "hash": None}
    if tenant is not None and defn.get("module_id") and defn["module_id"] not in tenant.modules:
        errs.append(f"The module '{defn['module_id']}' is not enabled for {tenant.display_name}.")
    for r in defn.get("startable_by") or []:
        if r not in permissions.ROLES:
            errs.append(f"startable_by names an unknown role '{r}'.")
    if _form_of(defn.get("instance_setup") or {}) is not None:
        errs += forms.check_schema(defn["instance_setup"]["form"], "setup form")
    by_key: dict[str, dict[str, Any]] = {}
    gate_ids: set[str] = set()
    rework_refs: list[tuple[str, str]] = []
    for i, s in enumerate(steps):
        where = f"Step {i + 1}"
        if not isinstance(s, dict) or not s.get("key"):
            errs.append(f"{where} needs a key.")
            continue
        key = str(s["key"])
        where = f"Step '{key}'"
        if key in by_key:
            errs.append(f"{where} appears twice.")
        by_key[key] = s
        t = s.get("type")
        if t in LATER:
            errs.append(f"{where}: {t} is not supported by this runtime yet (ADR-WORK-001).")
            continue
        if t not in SUPPORTED:
            errs.append(f"{where}: unknown step type '{t}'.")
            continue
        if t in ("START", "HUMAN_FORM", "HUMAN_REVIEW", "AGENT_PREPARE") and not s.get("next"):
            errs.append(f"{where}: a {STEP_LABEL[t]} step needs 'next'.")
        if t == "SYSTEM_VALIDATE":
            if not (s.get("on_success") and s.get("on_failure")):
                errs.append(f"{where}: a system validation needs 'on_success' and 'on_failure' (an unhandled outcome).")
            if not s.get("checks"):
                errs.append(f"{where}: a system validation needs at least one check.")
        if t == "GATE":
            if not s.get("checks"):
                errs.append(f"{where}: a gate needs at least one check.")
            if not (s.get("next") and s.get("on_failure")):
                errs.append(f"{where}: a gate needs 'next' and 'on_failure'.")
        for spec in (s.get("checks") or []) + (s.get("gates") or []):
            errs += gates.check_spec(spec, where)
        if t in HUMAN:
            a = s.get("assignee")
            if not isinstance(a, dict) or not (a.get("role") or a.get("starter") or a.get("from_setup")):
                errs.append(f"{where}: a human step needs an assignee (role, starter or from_setup).")
            elif a.get("role") and a["role"] not in permissions.ROLES:
                errs.append(f"{where}: unknown role '{a['role']}'.")
            for x in (a or {}).get("exclude") or []:
                if x not in EXCLUDES:
                    errs.append(f"{where}: exclude '{x}' is not one of {', '.join(EXCLUDES)}.")
            if _form_of(s) is not None:
                errs += forms.check_schema(s["form"], f"{where} form")
            if t in ("HUMAN_FORM", "HUMAN_REVIEW") and _form_of(s) is None:
                warns.append(f"{where}: no form; the person only confirms the step is done.")
        if s.get("stage") is not None and (not isinstance(s["stage"], str) or not 2 <= len(s["stage"]) <= 80):
            errs.append(f"{where}: 'stage' is a label of 2 to 80 characters.")
        if s.get("gate") is not None:
            g = s["gate"]
            if t not in ("HUMAN_DECISION", "HUMAN_APPROVAL"):
                errs.append(f"{where}: only a decision or approval step is a gate.")
            elif not isinstance(g, dict) or not g.get("id") or not g.get("name"):
                errs.append(f"{where}: a gate needs an id and a name.")
            else:
                if g["id"] in gate_ids:
                    errs.append(f"{where}: gate id '{g['id']}' is used twice.")
                gate_ids.add(g["id"])
                for spec in g.get("controls") or []:
                    errs += gates.check_spec(spec, f"{where} gate control")
                for h in g.get("hard_controls") or []:
                    if h not in [c if isinstance(c, str) else c.get("name") for c in g.get("controls") or []]:
                        errs.append(f"{where}: hard control '{h}' is not one of the gate's controls.")
                if g.get("postgate_review", "required") not in ("required", "off"):
                    errs.append(f"{where}: postgate_review is 'required' or 'off'.")
                if g.get("rework"):
                    rework_refs.append((key, str(g["rework"])))
        if t in ("HUMAN_DECISION", "HUMAN_APPROVAL"):
            routes = s.get("routes") or []
            keys = [r.get("key") for r in routes if isinstance(r, dict)]
            need = 2 if t == "HUMAN_DECISION" else 1
            if len(keys) < need or not all(keys):
                errs.append(f"{where}: a {STEP_LABEL[t].lower()} needs at least {need} routes, each with a key and next.")
            if len(set(keys)) != len(keys):
                errs.append(f"{where}: route keys repeat.")
            for r in routes:
                if isinstance(r, dict) and not r.get("next"):
                    errs.append(f"{where}: route '{r.get('key')}' has no 'next'.")
                if isinstance(r, dict) and not r.get("title"):
                    errs.append(f"{where}: route '{r.get('key')}' needs a title.")
            if t == "HUMAN_APPROVAL" and not ((s.get("assignee") or {}).get("exclude")):
                warns.append(f"{where}: no segregation of duties (exclude); the person who prepared may approve.")
    starts = [k for k, s in by_key.items() if s.get("type") == "START"]
    ends = [k for k, s in by_key.items() if s.get("type") == "END"]
    if len(starts) != 1:
        errs.append("A template has exactly one START step.")
    if not ends:
        errs.append("A template has at least one END step.")
    for k, s in by_key.items():
        for tgt in targets(s):
            if tgt not in by_key:
                errs.append(f"Step '{k}' goes to '{tgt}', which does not exist.")
    for k, tgt in rework_refs:
        if tgt not in by_key:
            errs.append(f"Step '{k}': the gate's rework step '{tgt}' does not exist.")
    if defn.get("module_id") == "budgeting_fpa":
        # FP&A policy (spec v2.0 D10, J2 require_postgate_agent_review: true): every gate is reviewed afterwards
        for k, s in by_key.items():
            if isinstance(s.get("gate"), dict) and s["gate"].get("postgate_review", "required") != "required":
                errs.append(f"Step '{k}': in Budgeting & FP&A every gate has a final agent review (postgate_review: required).")
    if not errs:
        errs += _graph_errors(by_key, starts[0], warns)
    body = {k: v for k, v in defn.items() if k not in ("layout",)}
    return {"ok": not errs, "errors": errs, "warnings": warns, "hash": store.sha256(body)}


def _graph_errors(by_key: dict[str, dict[str, Any]], start: str, warns: list[str]) -> list[str]:
    errs: list[str] = []
    seen, todo = set(), [start]
    while todo:
        k = todo.pop()
        if k in seen:
            continue
        seen.add(k)
        todo += targets(by_key[k])
    for k in by_key:
        if k not in seen:
            warns.append(f"Step '{k}' cannot be reached from START.")
    # every reachable step must reach an END
    reach_end = {k for k, s in by_key.items() if s.get("type") == "END"}
    changed = True
    while changed:
        changed = False
        for k, s in by_key.items():
            if k not in reach_end and any(t in reach_end for t in targets(s)):
                reach_end.add(k)
                changed = True
    for k in seen:
        if k not in reach_end:
            errs.append(f"From step '{k}' no END can be reached (a branch that never terminates).")
    # a loop must pass a human step: a cycle of only system steps would spin without anyone acting
    system = {k for k, s in by_key.items() if s.get("type") not in HUMAN}
    color: dict[str, int] = {}

    def dfs(k: str) -> bool:
        color[k] = 1
        for t in targets(by_key[k]):
            if t not in system:
                continue
            if color.get(t) == 1 or (color.get(t) is None and dfs(t)):
                return True
        color[k] = 2
        return False

    for k in system:
        if color.get(k) is None and dfs(k):
            errs.append("A loop runs through system steps only (no person acts in it): an unsafe loop.")
            break
    return errs


# ----------------------------------------------------------------------------------------------- simulation


def simulate(defn: dict[str, Any], scenario: dict[str, Any], tenant_id: str | None = None) -> dict[str, Any]:
    """A deterministic dry run (§13 test mode): checks pass or fail as the scenario says, routes are taken as it says
    (else the first), roles are held by the people the scenario lists (else by who holds them now). Returns the trace:
    each step, who would get it, what blocks it."""
    report = validate(defn)
    if not report["ok"]:
        return {"ok": False, "errors": report["errors"], "trace": []}
    by_key = {s["key"]: s for s in defn["steps"]}
    checks = scenario.get("checks") or {}
    routes = scenario.get("routes") or {}
    holders = scenario.get("role_holders")
    actors = scenario.get("actors") or {}
    starter = scenario.get("starter", "starter")
    trace: list[dict[str, Any]] = []
    deciders: set[str] = set()
    submitters: set[str] = set()
    counts: dict[str, int] = {}
    people = items.people(tenant_id) if tenant_id else {}

    def name(uid: str) -> str:
        return (people.get(uid) or {}).get("name") or uid

    key = next(k for k, s in by_key.items() if s["type"] == "START")
    for _ in range(80):
        s = by_key[key]
        counts[key] = counts.get(key, 0) + 1
        entry: dict[str, Any] = {"step": key, "type": s["type"], "title": s.get("title") or STEP_LABEL[s["type"]],
                                 "iteration": counts[key]}
        trace.append(entry)
        if counts[key] > MAX_ITERATIONS:
            entry["blocked"] = f"Step '{key}' ran {MAX_ITERATIONS} times: the process stops for an administrator."
            break
        t = s["type"]
        if t == "END":
            entry["outcome"] = "Process complete"
            break
        if t in ("START", "AGENT_PREPARE"):
            key = s["next"]
            continue
        if t in ("SYSTEM_VALIDATE", "GATE"):
            results = [{"check": (c if isinstance(c, str) else c["name"]),
                        "ok": bool(checks.get(c if isinstance(c, str) else c["name"], True))} for c in s["checks"]]
            entry["checks"] = results
            ok = all(r["ok"] for r in results)
            entry["outcome"] = "passed" if ok else "failed"
            key = (s.get("on_success") or s.get("next")) if ok else s["on_failure"]
            continue
        a = s.get("assignee") or {}
        if a.get("role"):
            pool = list((holders or {}).get(a["role"], []) if holders is not None else
                        (permissions.people_with_role(tenant_id, a["role"]) if tenant_id else []))
        elif a.get("starter"):
            pool = [starter]
        else:
            pool = [f"setup:{a.get('from_setup')}"]
        excluded = set()
        for x in a.get("exclude") or []:
            excluded |= {"started_by": {starter}, "submitters": submitters, "deciders": deciders}[x]
        eligible = [p for p in pool if p not in excluded]
        entry["role"] = a.get("role")
        entry["assigned_to"] = name(eligible[0]) if len(eligible) == 1 else None
        entry["queue"] = [name(p) for p in eligible] if len(eligible) > 1 else []
        actor = actors.get(key) or (eligible[0] if eligible else None)
        if not eligible:
            entry["blocked"] = (f"Nobody may take this step: no one holds {a.get('role')}" if not pool
                                else "Everyone holding the role is excluded by segregation of duties")
            break
        if actor in excluded:
            entry["blocked"] = f"{name(actor)} is excluded from this step (segregation of duties): the attempt is refused."
            break
        if s.get("gates"):
            entry["gates"] = [{"check": (g if isinstance(g, str) else g["name"]),
                               "ok": bool(checks.get(g if isinstance(g, str) else g["name"], True))} for g in s["gates"]]
            if not all(g["ok"] for g in entry["gates"]):
                entry["blocked"] = "A gate fails: the decision cannot be confirmed until it passes."
                break
        if t in ("HUMAN_FORM", "HUMAN_REVIEW"):
            submitters.add(actor)
            key = s["next"]
        else:
            deciders.add(actor)
            chosen = routes.get(key) or s["routes"][0]["key"]
            r = next((r for r in s["routes"] if r["key"] == chosen), None)
            if not r:
                entry["blocked"] = f"Route '{chosen}' does not exist on this step."
                break
            entry["route"] = chosen
            key = r["next"]
    return {"ok": True, "trace": trace, "warnings": report["warnings"]}


# ----------------------------------------------------------------------------------------------- module catalogue


def _resolve_forms(defn: dict[str, Any], base: Path) -> dict[str, Any]:
    """Replace ``form: forms/x.schema.json`` references with the schema itself (a version carries its forms)."""
    d = copy.deepcopy(defn)

    def res(holder: dict[str, Any]) -> None:
        f = holder.get("form")
        if isinstance(f, str):
            p = (base / f).resolve()
            if base.resolve() not in p.parents or not p.exists():
                raise ValueError(f"form {f} not found in the module")
            form = json.loads(p.read_text())
            if form.get("type") == "object" and isinstance(form.get("properties"), dict):
                form["x-order"] = list(form["properties"])  # the file's order; the database does not keep key order
            holder["form"] = form

    if isinstance(d.get("instance_setup"), dict):
        res(d["instance_setup"])
    for s in d.get("steps") or []:
        if isinstance(s, dict):
            res(s)
    return d


def module_catalog(modules: tuple[str, ...] | list[str] | None = None) -> list[dict[str, Any]]:
    """The templates the modules provide (``modules/<id>/processes/*.yaml``), forms resolved; only of ``modules``."""
    out = []
    for mdir in sorted(MODULES.iterdir()) if MODULES.exists() else []:
        if mdir.name.startswith("_") or not (mdir / "processes").exists():
            continue
        if modules is not None and mdir.name not in modules:
            continue
        for p in sorted((mdir / "processes").glob("*.yaml")):
            try:
                d = _resolve_forms(yaml.safe_load(p.read_text()) or {}, mdir)
            except (ValueError, yaml.YAMLError) as exc:
                out.append({"module_id": mdir.name, "file": p.name, "error": str(exc)})
                continue
            d.setdefault("module_id", mdir.name)
            out.append({"module_id": mdir.name, "file": p.name, "definition": d, "report": validate(d)})
    return out


# ----------------------------------------------------------------------------------------------- tenant templates


def _tenant(tenant_id: str) -> tenancy.Tenant:
    t = tenancy._load(tenant_id)
    if t is None:
        raise HTTPException(403, "No organisation.")
    return t


def list_templates(tenant_id: str) -> list[dict[str, Any]]:
    rows = store.q("""SELECT t.*, v.version AS latest_version, v.published_at, v.hash AS latest_hash
                        FROM process_template t LEFT JOIN process_template_version v
                          ON v.tenant_id=t.tenant_id AND v.id=t.latest_version_id
                       WHERE t.tenant_id=%s ORDER BY t.name""", (tenant_id,))
    for r in rows:
        r["running"] = (store.q("""SELECT count(*) AS n FROM process_instance p JOIN process_template_version v
                                     ON v.tenant_id=p.tenant_id AND v.id=p.template_version_id
                                    WHERE p.tenant_id=%s AND v.template_id=%s AND p.status='running'""",
                                (tenant_id, r["id"]), one=True) or {}).get("n", 0)
    return rows


def get_template(tenant_id: str, template_id: str) -> dict[str, Any]:
    t = store.q("SELECT * FROM process_template WHERE tenant_id=%s AND id=%s", (tenant_id, template_id), one=True)
    if not t:
        raise HTTPException(404, "No such template")
    t["versions"] = store.q("SELECT id, version, hash, publisher_id, reason, published_at, validation_report "
                            "FROM process_template_version WHERE tenant_id=%s AND template_id=%s ORDER BY version DESC",
                            (tenant_id, template_id))
    return t


def adopt(tenant_id: str, admin: str, module_id: str, file: str) -> dict[str, Any]:
    """Copy a module's template into the organisation as a draft (a customer's copy is configuration, §12)."""
    permissions.need(tenant_id, admin, "process:configure", "Only an administrator configures processes.")
    tenant = _tenant(tenant_id)
    from auto_ontology.server.fpa import ledger  # noqa: PLC0415

    entry = next((e for e in module_catalog(ledger.offered(tenant_id, tenant.modules))
                  if e["module_id"] == module_id and e["file"] == file), None)
    if not entry or "definition" not in entry:
        raise HTTPException(404, "No such module template for your organisation's modules.")
    return create_draft(tenant_id, admin, entry["definition"], origin=f"module:{module_id}/{file}")


def create_draft(tenant_id: str, admin: str, defn: dict[str, Any], origin: str = "tenant") -> dict[str, Any]:
    permissions.need(tenant_id, admin, "process:configure", "Only an administrator configures processes.")
    code = str(defn.get("id") or "").strip()
    if not code or not code.replace("_", "").isalnum():
        raise HTTPException(422, "A template id of letters, digits and underscores.")
    if store.q("SELECT 1 FROM process_template WHERE tenant_id=%s AND code=%s", (tenant_id, code)):
        raise HTTPException(409, f"Your organisation already has a template '{code}'.")
    with store.tx() as cur:
        t = store.row(cur.execute(
            """INSERT INTO process_template (tenant_id, code, module_id, name, draft, origin, created_by)
               VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, code, str(defn.get("module_id") or ""), str(defn.get("title") or code), store.j(defn), origin,
             admin)).fetchone())
        store.event(cur, tenant_id, "template_drafted", actor_type="human", actor_id=admin, correlation_id=items.correlation(),
                    payload={"template_id": t["id"], "code": code, "origin": origin})
    return t


def save_draft(tenant_id: str, admin: str, template_id: str, defn: dict[str, Any], draft_rev: int) -> dict[str, Any]:
    """Save the draft (conflict-protected by ``draft_rev``); never touches a published version."""
    permissions.need(tenant_id, admin, "process:configure", "Only an administrator configures processes.")
    t = get_template(tenant_id, template_id)
    if str(defn.get("id")) != t["code"]:
        raise HTTPException(422, "The template id cannot change; make a new template instead.")
    with store.tx() as cur:
        row = cur.execute("UPDATE process_template SET draft=%s, draft_rev=draft_rev+1, name=%s, updated_at=now() "
                          "WHERE tenant_id=%s AND id=%s AND draft_rev=%s RETURNING *",
                          (store.j(defn), str(defn.get("title") or t["name"]), tenant_id, template_id, draft_rev)).fetchone()
        if not row:
            raise HTTPException(409, "Someone saved this draft after you opened it: reload it first.")
        store.event(cur, tenant_id, "template_draft_saved", actor_type="human", actor_id=admin,
                    correlation_id=items.correlation(), payload={"template_id": template_id, "rev": row["draft_rev"]})
    return store.row(row)


def publish(tenant_id: str, admin: str, template_id: str, reason: str, draft_rev: int) -> dict[str, Any]:
    """Publish the draft as the next immutable version, if it validates; running processes keep their version."""
    permissions.need(tenant_id, admin, "process:publish", "Only an administrator publishes a process.")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "Give a reason for publishing (at least 5 characters).")
    tenant = _tenant(tenant_id)
    t = get_template(tenant_id, template_id)
    if t["draft_rev"] != draft_rev:
        raise HTTPException(409, "The draft changed after you opened it: reload and validate again.")
    report = validate(t["draft"], tenant)
    if not report["ok"]:
        raise HTTPException(422, {"message": "The template does not validate.", "errors": report["errors"]})
    with store.tx() as cur:
        n = (cur.execute("SELECT coalesce(max(version), 0) AS n FROM process_template_version WHERE tenant_id=%s "
                         "AND template_id=%s", (tenant_id, template_id)).fetchone())["n"]
        latest = cur.execute("SELECT hash FROM process_template_version WHERE tenant_id=%s AND template_id=%s "
                             "ORDER BY version DESC LIMIT 1", (tenant_id, template_id)).fetchone()
        if latest and latest["hash"] == report["hash"]:
            raise HTTPException(409, "Nothing changed since the last published version.")
        v = store.row(cur.execute(
            """INSERT INTO process_template_version (tenant_id, template_id, version, definition, hash, validation_report,
                   publisher_id, reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (tenant_id, template_id, n + 1, store.j({**t["draft"], "version": n + 1}), report["hash"], store.j(report),
             admin, reason.strip())).fetchone())
        cur.execute("UPDATE process_template SET latest_version_id=%s, status='active', updated_at=now() "
                    "WHERE tenant_id=%s AND id=%s", (v["id"], tenant_id, template_id))
        store.event(cur, tenant_id, "template_published", actor_type="human", actor_id=admin,
                    correlation_id=items.correlation(), reason=reason.strip(), template_version_id=v["id"],
                    payload={"template_id": template_id, "version": n + 1, "hash": report["hash"]})
    return v


def retire(tenant_id: str, admin: str, template_id: str, reason: str) -> dict[str, Any]:
    """Stop new processes from this template; running ones carry on with their version (§7.3)."""
    permissions.need(tenant_id, admin, "process:publish", "Only an administrator retires a process.")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "Give a reason.")
    get_template(tenant_id, template_id)
    with store.tx() as cur:
        row = store.row(cur.execute("UPDATE process_template SET status='retired', updated_at=now() WHERE tenant_id=%s "
                                    "AND id=%s RETURNING *", (tenant_id, template_id)).fetchone())
        store.event(cur, tenant_id, "template_retired", actor_type="human", actor_id=admin,
                    correlation_id=items.correlation(), reason=reason.strip(), payload={"template_id": template_id})
    return row


def default_path(defn: dict[str, Any]) -> list[str]:
    """The steps a process goes through when every check passes and every decision takes its first route."""
    by = {s["key"]: s for s in defn.get("steps") or [] if isinstance(s, dict) and s.get("key")}
    key = next((k for k, s in by.items() if s.get("type") == "START"), None)
    out: list[str] = []
    while key and key in by and key not in out:
        out.append(key)
        s = by[key]
        first = (s.get("routes") or [{}])[0]
        key = s.get("next") or s.get("on_success") or (first.get("next") if isinstance(first, dict) else None)
    return out


EXCLUDE_LABEL = {"started_by": "Not the person who started it", "submitters": "Not who filled in an earlier step",
                 "deciders": "Not who decided an earlier step"}


def plan(tenant_id: str, defn: dict[str, Any], starter: str, holders: dict[str, list[str]],
         names: dict[str, str]) -> list[dict[str, Any]]:
    """A definition's stages and steps as a read-only preview before anything starts: who does each step (the role
    and who holds it now), which steps are gates, which an agent prepares, which only happen on another branch.
    Nobody is assigned here: the runtime assigns each step when it starts (``runtime.resolve_assignee``). Steps that
    share a ``stage`` label are one stage; any other step is a stage of its own (as ``runtime.stages``)."""
    path = set(default_path(defn))
    mode = policies.agent_mode(tenant_id, defn.get("module_id"))
    setup_props = (((defn.get("instance_setup") or {}).get("form") or {}).get("properties") or {})
    groups: list[dict[str, Any]] = []
    for s in defn.get("steps") or []:
        if not isinstance(s, dict) or s.get("type") in ("START", "END") or not s.get("key"):
            continue
        t = s.get("type")
        a = (s.get("assignee") or {}) if t in HUMAN else {}
        role = a.get("role")
        excl = [x for x in a.get("exclude") or [] if x in EXCLUDES]
        field = None
        if t not in HUMAN:
            kind, who = ("agent" if t == "AGENT_PREPARE" else "system"), []
        elif role:
            pool = holders.get(role, [])
            eligible = [u for u in pool if not ("started_by" in excl and u == starter)]
            kind = ("person" if len(eligible) == 1 else "queue" if eligible else "excluded" if pool else "nobody")
            who = [names.get(u, u) for u in eligible]
        elif a.get("starter"):
            kind, who = "starter", [names.get(starter, starter)]
        else:
            f = str(a.get("from_setup") or "")
            kind, who = "setup", []
            field = (setup_props.get(f) or {}).get("title") or f
        gate = s.get("gate") if isinstance(s.get("gate"), dict) else None
        step = {"key": s["key"], "type": t, "title": s.get("title") or STEP_LABEL.get(t, t), "role": role,
                "role_label": permissions.ROLES.get(role or "", {}).get("label"),
                "gate": {"id": gate.get("id"), "name": gate.get("name")} if gate else None,
                "agent_prepares": t in HUMAN and bool(s.get("preparation")) and mode == "AUTO_PREPARE",
                "conditional": s["key"] not in path, "excludes": [EXCLUDE_LABEL[x] for x in excl],
                "assignment": {"kind": kind, "names": who, "setup_field": field}}
        label = s.get("stage") if isinstance(s.get("stage"), str) else None
        if label and groups and groups[-1]["label"] == label:
            groups[-1]["steps"].append(step)
        else:
            groups.append({"stage": label or step["title"], "label": label, "steps": [step]})
    for g in groups:
        g["conditional"] = all(x["conditional"] for x in g["steps"])
        del g["label"]
    return groups


def startable(tenant_id: str, user_id: str) -> list[dict[str, Any]]:
    """The published, active templates this person may start (by role, §10.3), each with its plan for the New
    workflow wizard: the stages and steps (:func:`plan`), who holds each role now, and why a person may not start it.
    Read-only."""
    perms = permissions.permissions_of(tenant_id, user_id)
    roles = permissions.roles_of(tenant_id, user_id)
    holders: dict[str, list[str]] = {}
    names: dict[str, str] | None = None
    out = []
    for t in list_templates(tenant_id):
        if t["status"] != "active" or not t["latest_version_id"]:
            continue
        v = store.q("SELECT definition FROM process_template_version WHERE tenant_id=%s AND id=%s",
                    (tenant_id, t["latest_version_id"]), one=True)
        d = v["definition"]
        if names is None:  # once per call: who holds which role, and their names
            for uid, rs in permissions.role_holders(tenant_id).items():
                for r in rs:
                    holders.setdefault(r, []).append(uid)
            names = {uid: p.get("name") or uid for uid, p in items.people(tenant_id).items()}
        allowed = set(d.get("startable_by") or [])
        can = "process:start" in perms and (not allowed or bool(allowed & roles))
        stages = plan(tenant_id, d, user_id, holders, names)
        used = sorted(allowed | {x["role"] for g in stages for x in g["steps"] if x["role"]})
        why_not = None
        if "process:start" not in perms:
            why_not = "Starting a workflow needs a business role; an administrator grants roles in Admin."
        elif not can:
            ls = permissions.labels(sorted(allowed)) or ["a role named in the template"]
            why_not = f"Started by {', '.join(ls[:-1]) + ' or ' + ls[-1] if len(ls) > 1 else ls[0]}."
        out.append({"id": t["id"], "code": t["code"], "name": t["name"], "module_id": t["module_id"],
                    "version": t["latest_version"], "version_id": t["latest_version_id"],
                    "description": d.get("description", ""), "setup_form": (d.get("instance_setup") or {}).get("form"),
                    "startable_by": sorted(allowed), "startable_by_labels": permissions.labels(sorted(allowed)),
                    "can_start": can, "why_not": why_not,
                    # an FP&A workspace is made with its own wizard (runtime.start refuses it)
                    "start_via": "fpa_workspace" if d.get("module_id") == "budgeting_fpa" and d.get("template_key")
                    else None, "template_key": d.get("template_key"),
                    "stages": stages, "stage_count": sum(1 for g in stages if not g["conditional"]),
                    "gates": [x["gate"] for g in stages for x in g["steps"] if x["gate"]],
                    "role_holders": {r: [names.get(u, u) for u in holders.get(r, [])] for r in used}})
    return out
