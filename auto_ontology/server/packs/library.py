"""The organisation's AI library (Admin → Prompts, Skills, Tools).

- **Tools** are what the platform can do for people: build a PowerPoint deck, analyse a tile, suggest dashboards, design
  a brand. A tool is code; what it writes and how it looks come from skills. A tool has skill *slots*: a **content**
  skill (what to say and in which voice) and, for tools that make a document, a **format** skill (layout, colours,
  fonts, which elements appear). The administrator picks the skill per slot and can switch a tool off.
- **Skills** are reusable instructions. Built-in skills ship with the platform and its modules (read-only); the
  organisation's own skills are written here, start as a draft and are used only once an administrator approves them
  with a reason. A format skill carries settings the tool applies (e.g. the deck's accent colour and fonts).
- **Prompts** are the system prompts of the AI pipeline (`packs/prompts/*.md`, `modules/<id>/prompts/*.md`, and the
  Work runtime's own `work/prompts/{prepare,alternative,gate_review}.md`). Since Step 03 an organisation's version of a
  prompt is an immutable *revision* (``ai_governance.revisions``): draft → tested → in review → approved → active, with
  four-eyes for the decision-critical prompts the Work preparer and the gate reviewer run on, and rollback. The
  pipeline reads the organisation's active approved revision through `prompt_text`; the Work runtime through the one
  resolver (``ai_governance.resolver.resolve_bundle``). The earlier mutable ``org_prompt_override`` row of a
  non-critical prompt still applies until a reviewed revision replaces it (snapshot: ``revisions.migrate_overrides``);
  a decision-critical prompt is never changed that way.

Every change is recorded in the admin audit trail with its reason. Same features for every organisation.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy

from .admin import _admin, _audit, _conn, _reason

router = APIRouter()
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[3]
PLATFORM_PROMPTS = Path(__file__).parent / "prompts"
MODULES = ROOT / "modules"
#: the Work runtime's own prompts, governed like the others (Step 03 §2.1: one resolver for what Work really runs)
WORK_PROMPTS = Path(__file__).resolve().parents[1] / "work" / "prompts"
WORK_PROMPT_KEYS = ("prepare", "alternative", "gate_review")

DDL = """
CREATE TABLE IF NOT EXISTS org_skill (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, name text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('content', 'format')), tools text[] NOT NULL DEFAULT '{}',
    body text NOT NULL DEFAULT '', settings jsonb NOT NULL DEFAULT '{}',
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'retired')), version int NOT NULL DEFAULT 1,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    approved_by text, approved_at timestamptz, reason text);
CREATE INDEX IF NOT EXISTS org_skill_tenant ON org_skill (tenant_id);
CREATE TABLE IF NOT EXISTS org_prompt_override (
    tenant_id text NOT NULL, key text NOT NULL, body text NOT NULL, version int NOT NULL DEFAULT 1,
    by_user text NOT NULL, at timestamptz NOT NULL DEFAULT now(), reason text NOT NULL, PRIMARY KEY (tenant_id, key));
CREATE TABLE IF NOT EXISTS org_tool_setting (
    tenant_id text NOT NULL, tool_id text NOT NULL, enabled boolean NOT NULL DEFAULT true,
    content_skill text, format_skill text, by_user text NOT NULL, at timestamptz NOT NULL DEFAULT now(), reason text,
    PRIMARY KEY (tenant_id, tool_id));
"""
_ready = False


def _ensure() -> None:
    global _ready
    if not _ready:
        with _conn() as c:
            c.execute(DDL)
        _ready = True


# ----------------------------------------------------------------------------------------------- tools

# A tool's slots name the kind of skill they take. "authority": what the tool may do — read data, or produce a file;
# no tool approves, publishes or changes a figure.
TOOLS: list[dict[str, Any]] = [
    {"id": "powerpoint", "title": "PowerPoint deck", "authority": "produce",
     "description": "Builds a storyline deck from dashboards: one slide per tile with an action title, the chart or table, a "
                    "takeaway and its source. Used by Reports (download and weekly schedules).",
     "slots": ["content", "format"], "prompts": [], "where": "Reports → Download / Schedules"},
    {"id": "designed_deck", "title": "Designed deck (SlidePoise)", "authority": "produce",
     "description": "The PowerPoint deck designed slide by slide by an AI agent with SlidePoise, in the background on the "
                    "machine that runs the deck runner (about 20 minutes for 8 slides, one deck at a time). It starts from "
                    "the PowerPoint deck and its content skill and is checked: a number the data does not have keeps the "
                    "deck under review. Uses the agent's image generation.",
     "slots": [], "prompts": [], "where": "Export → Designed deck · Reports"},
    {"id": "tile_analysis", "title": "Tile analysis", "authority": "read",
     "description": "The ✦ Analyse of a dashboard tile: what stands out, why, and what to do, from the tile's own rows and its "
                    "evidence queries; every figure is checked against them.",
     "slots": ["content"], "prompts": ["*/analysis", "*/analysis_ar"], "where": "Dashboards → ✦ Analyse"},
    {"id": "dashboard_composer", "title": "Dashboard composer", "authority": "propose",
     "description": "Builds a person's own dashboard from a description: first up to three questions that sharpen the request "
                    "(who it is for, which measures, the breakdown, the period), then existing tiles where they fit and "
                    "checked, read-only AI tiles for the rest.",
     "slots": [], "prompts": ["platform/dashboard_interview"], "where": "Dashboards → New dashboard"},
    {"id": "dashboard_suggestions", "title": "Dashboard suggestions", "authority": "read",
     "description": "Proposes three dashboards to compose, from a person's business function, the tiles they use and the "
                    "organisation's modules.",
     "slots": [], "prompts": ["platform/dashboard_suggestions"], "where": "Dashboards → New dashboard"},
    {"id": "brand_designer", "title": "Brand designer", "authority": "propose",
     "description": "Reads screenshots, measures their colours and proposes the organisation's palette; an administrator "
                    "applies it with a reason.",
     "slots": [], "prompts": ["platform/brand_roles"], "where": "Admin → Brand", "fixed": True},
    # Budgeting & FP&A (spec v2.0 J1): read / verify / propose only — none approves, publishes or transfers
    {"id": "fpa_analyse", "title": "FP&A analysis", "authority": "read",
     "description": "Explains an FP&A tile or variance from the figures the server computed (engine runs, actuals, plans); "
                    "separates calculated contributions from hypotheses.",
     "slots": ["content"], "prompts": ["budgeting_fpa/analysis", "budgeting_fpa/financial_summary"],
     "where": "Budgeting & FP&A → Analyse"},
    {"id": "scenario_preview", "title": "Scenario preview", "authority": "read",
     "description": "Asks the planning engine for a what-if: baseline, scenario and delta with tie-outs and constraints. "
                    "A preview is never an official forecast.",
     "slots": [], "prompts": [], "where": "Planning → Scenarios", "fixed": True},
    {"id": "gate_final_review", "title": "Final agent review after a gate", "authority": "propose",
     "description": "After every FP&A gate decision: checks the exact version decided with the deterministic controls and "
                    "returns cited findings; the server's policy, not the agent, decides whether the gate passes.",
     "slots": [], "prompts": ["budgeting_fpa/gate_final_review"], "where": "Projects → workspace gates", "fixed": True},
    {"id": "peer_extract", "title": "Peer fact extraction", "authority": "read",
     "description": "Reads XBRL facts of official filings (SEC EDGAR) with their accession number, tag and period; nothing "
                    "is certified until a person reviews it.",
     "slots": [], "prompts": ["budgeting_fpa/peer_extraction"], "where": "Peer Benchmarking"},
    {"id": "peer_normalize", "title": "Peer KPI normalisation", "authority": "propose",
     "description": "Proposes comparability notes and exclusions for a peer basket; ratios are computed deterministically.",
     "slots": [], "prompts": ["budgeting_fpa/peer_review"], "where": "Peer Benchmarking → review"},
    {"id": "forecast_widget_publish", "title": "Forecast widget placement", "authority": "propose",
     "description": "Places an approved forecast widget on Planning, the cockpit or a forecast-cycle workspace; publishing "
                    "stays with the administrator in Predictive Intelligence.",
     "slots": [], "prompts": [], "where": "Admin → Predictive Intelligence → widgets", "fixed": True},
]
TOOL_IDS = {t["id"] for t in TOOLS}

# ----------------------------------------------------------------------------------------------- built-in skills

# Format skills for documents. The settings are what the PowerPoint tool applies (packs/deck.py `theme`).
# The source line under every slide is not a setting: every figure on a slide names where it comes from.
FORMAT_DEFAULTS = {"accent": "#5A00DB", "accent_soft": "#F4F0FD", "heading_font": "Georgia", "body_font": "Arial",
                   "decision_callouts": True}
FORMAT_FIELDS = {
    "accent": "Accent colour (titles' rule, figures, the first chart series)",
    "accent_soft": "Callout background",
    "heading_font": "Font of slide titles",
    "body_font": "Font of all other text",
    "decision_callouts": "Show takeaways as a highlighted decision box",
}
BUILTIN_FORMAT = {
    "builtin:format:storyline": {"name": "Storyline (default)", "kind": "format", "tools": ["powerpoint"],
                                 "body": "Consulting-style storyline: serif action titles, violet accent and a highlighted "
                                         "decision box.",
                                 "settings": dict(FORMAT_DEFAULTS)},
    "builtin:format:minimal": {"name": "Minimal", "kind": "format", "tools": ["powerpoint"],
                               "body": "Quiet and compact: sans-serif throughout, indigo accent, takeaways as plain text.",
                               "settings": {**FORMAT_DEFAULTS, "accent": "#5E6AD2", "accent_soft": "#EEF0FB",
                                            "heading_font": "Arial", "decision_callouts": False}},
    "builtin:format:board_print": {"name": "Board print", "kind": "format", "tools": ["powerpoint"],
                                   "body": "For printed board packs: near-black accent, serif titles, decision boxes.",
                                   "settings": {**FORMAT_DEFAULTS, "accent": "#1F2937", "accent_soft": "#F3F4F6"}},
}


def _deprecated_modules() -> set[str]:
    """The module folders set to deprecated: their skills are no longer listed (owner, 20 Nov 2026)."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        return {mid for mid, m in registry.modules().items() if m.manifest.get("status") == "deprecated"}
    except Exception:  # noqa: BLE001
        return set()


def coming_soon_library() -> dict[str, list[dict[str, Any]]]:
    """The tools, skills and plugins the reference names that do not exist yet (modules/_platform/
    coming_soon_library.yaml): listed as coming soon, never attachable or callable."""
    try:
        import yaml  # noqa: PLC0415

        data = yaml.safe_load((MODULES / "_platform" / "coming_soon_library.yaml").read_text()) or {}
    except Exception:  # noqa: BLE001
        data = {}
    return {k: [{**x, "status": "coming_soon"} for x in data.get(k) or []] for k in ("tools", "skills", "plugins")}


def _builtin_skills() -> dict[str, dict[str, Any]]:
    from . import reports  # noqa: PLC0415

    out: dict[str, dict[str, Any]] = {}
    for k, v in reports.SKILLS.items():
        out[f"builtin:report:{k}"] = {"name": v["name"], "kind": "content", "tools": ["powerpoint"], "body": v["text"],
                                      "settings": {}, "source": "Reports"}
    for k, v in BUILTIN_FORMAT.items():
        out[k] = {**v, "source": "Platform"}
    gone = _deprecated_modules()
    if MODULES.exists():
        for d in sorted(MODULES.iterdir()):
            if d.name in gone:
                continue
            # a module's skills serve tile analysis and the module's own content tools (prompts under the module)
            own = [t["id"] for t in TOOLS if "content" in t["slots"] and any(q.startswith(f"{d.name}/") for q in t["prompts"])]
            for p in sorted((d / "skills").glob("*.md")) if (d / "skills").exists() and not d.name.startswith("_") else []:
                out[f"builtin:{d.name}:{p.stem}"] = {"name": f"{d.name.replace('_', ' ').capitalize()} · {p.stem.replace('_', ' ')}",
                                                    "kind": "content", "tools": ["tile_analysis", *own], "body": p.read_text().strip(),
                                                    "settings": {}, "source": f"Module {d.name}"}
    return out


def _org_skills(tenant_id: str) -> list[dict[str, Any]]:
    _ensure()
    with _conn() as c:
        return c.execute("SELECT * FROM org_skill WHERE tenant_id=%s ORDER BY status <> 'approved', updated_at DESC",
                         (tenant_id,)).fetchall()


def skill(tenant_id: str, ref: str | None) -> dict[str, Any] | None:
    """A skill by reference: `builtin:…` or `org:<id>` (only an approved one of this organisation)."""
    if not ref:
        return None
    if ref.startswith("builtin:"):
        b = _builtin_skills().get(ref)
        return {**b, "ref": ref} if b else None
    if ref.startswith("org:") and ref[4:].isdigit():
        _ensure()
        with _conn() as c:
            r = c.execute("SELECT * FROM org_skill WHERE id=%s AND tenant_id=%s AND status='approved'", (int(ref[4:]), tenant_id)).fetchone()
        return {**r, "ref": ref} if r else None
    return None


# ----------------------------------------------------------------------------------------------- what tools read


def tool_setting(tenant_id: str, tool_id: str) -> dict[str, Any]:
    _ensure()
    with _conn() as c:
        r = c.execute("SELECT * FROM org_tool_setting WHERE tenant_id=%s AND tool_id=%s", (tenant_id, tool_id)).fetchone()
    return r or {"enabled": True, "content_skill": None, "format_skill": None}


def require_tool(tenant_id: str, tool_id: str) -> None:
    """Refuse a switched-off tool (the endpoints that run it call this)."""
    if not tool_setting(tenant_id, tool_id)["enabled"]:
        title = next((t["title"] for t in TOOLS if t["id"] == tool_id), tool_id)
        raise HTTPException(403, f"{title} is switched off for your organisation (Admin → Tools).")


def content_for(tenant_id: str, tool_id: str) -> str:
    """The content skill the organisation chose for a tool, as instruction text ("" when none)."""
    s = skill(tenant_id, tool_setting(tenant_id, tool_id).get("content_skill"))
    return (s or {}).get("body", "").strip()


def format_for(tenant_id: str, tool_id: str) -> dict[str, Any]:
    """The format settings the organisation chose for a tool: the default storyline unless a format skill is set."""
    s = skill(tenant_id, tool_setting(tenant_id, tool_id).get("format_skill"))
    return {**FORMAT_DEFAULTS, **((s or {}).get("settings") or {})}


def stamp(tenant_id: str, tool_id: str) -> str:
    """A short hash of the tool's chosen skills, for caches keyed on what was generated."""
    st = tool_setting(tenant_id, tool_id)
    parts = [str(st.get("content_skill")), str(st.get("format_skill"))]
    for ref in (st.get("content_skill"), st.get("format_skill")):
        s = skill(tenant_id, ref)
        parts.append(str((s or {}).get("version", (s or {}).get("body", ""))))
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:8]


# ----------------------------------------------------------------------------------------------- prompts


def _prompt_files() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(PLATFORM_PROMPTS.glob("*.md")):
        out[f"platform/{p.stem}"] = {"path": p, "source": "Platform"}
    for stem in WORK_PROMPT_KEYS:
        if (WORK_PROMPTS / f"{stem}.md").exists():
            out[f"work/{stem}"] = {"path": WORK_PROMPTS / f"{stem}.md", "source": "Work"}
    if MODULES.exists():
        for d in sorted(MODULES.iterdir()):
            if d.name.startswith("_") or not (d / "prompts").exists():
                continue
            for p in sorted((d / "prompts").glob("*.md")):
                out[f"{d.name}/{p.stem}"] = {"path": p, "source": f"Module {d.name}", "module": d.name}
    return out


def _used_by(key: str) -> list[str]:
    stem = key.split("/", 1)[1]
    tools = [t["title"] for t in TOOLS if key in t["prompts"] or f"*/{stem}" in t["prompts"]]
    mod = key.split("/", 1)[0]
    agents = []
    if mod != "platform":
        try:
            from modules._platform import registry  # noqa: PLC0415

            m = registry.get(mod)
            if m is not None:
                agents = [f"agent {a}" for a, spec in m.agents().items() if stem in (spec.get("prompts") or [])]
        except ImportError:
            pass
    return tools + agents + _logical_users(key)


def _logical_users(key: str) -> list[str]:
    """The logical agents (agents_registry.CATALOG) whose prompt bundle or shipped candidates name this prompt."""
    from auto_ontology.server import agents_registry as ar  # noqa: PLC0415

    mod = key.split("/", 1)[0]
    out = []
    for a in ar.CATALOG:
        keys = {k.replace("{module}", mod) for _n, k in a.prompt_layers} | set(a.candidate_prompts)
        if key in keys:
            out.append(a.name)
    return out


def _prompt_name(key: str) -> str:
    """A readable name: the logical agent a shipped ff_ prompt belongs to, else the file name in words."""
    stem = key.split("/", 1)[1]
    if stem.startswith("ff_"):
        from auto_ontology.server import agents_registry as ar  # noqa: PLC0415

        for a in ar.CATALOG:
            if any(k == key for n, k in a.prompt_layers if n == 2) or key in a.candidate_prompts:
                return a.name
        words = stem[3:].replace("_", " ")
        return words[:1].upper() + words[1:]
    return stem.replace("_", " ")


def _override(tenant_id: str, key: str) -> dict[str, Any] | None:
    _ensure()
    with _conn() as c:
        return c.execute("SELECT * FROM org_prompt_override WHERE tenant_id=%s AND key=%s", (tenant_id, key)).fetchone()


def prompt_text(tenant_id: str | None, key: str, default: str) -> str:
    """The organisation's version of a pipeline prompt when it has one, else the shipped text: its active approved
    revision first; else (until one is activated) the legacy override row of a non-critical prompt; else the default.
    A non-critical style prompt may fall back on a store error (Step 03 §4.2); critical Work runs use the resolver."""
    from auto_ontology.server.ai_governance import resolver, revisions  # noqa: PLC0415

    if tenant_id:
        rev = resolver.prompt_text(tenant_id, key, default)
        if rev is not None:
            return rev
        try:
            if key in revisions.critical_keys() or key in revisions.LOCKED_KEYS:
                return default  # never a mutable override for a decision-critical or locked prompt
        except Exception:  # noqa: BLE001
            return default
    if tenant_id:
        try:
            o = _override(tenant_id, key)
            if o:
                return o["body"]
        except Exception:  # noqa: BLE001 — the shipped prompt always works
            pass
    return default


# ----------------------------------------------------------------------------------------------- views


def library_view(tenant: tenancy.Tenant) -> dict[str, Any]:
    _ensure()
    builtins = _builtin_skills()
    org = _org_skills(tenant.tenant_id)
    with _conn() as c:
        settings = {r["tool_id"]: r for r in c.execute("SELECT * FROM org_tool_setting WHERE tenant_id=%s", (tenant.tenant_id,)).fetchall()}
        overrides = {r["key"]: r for r in c.execute("SELECT key, version, by_user, at, reason FROM org_prompt_override WHERE tenant_id=%s",
                                                    (tenant.tenant_id,)).fetchall()}
    skills = ([{"ref": k, **v, "status": "built-in", "builtin": True} for k, v in builtins.items()]
              + [{"ref": f"org:{r['id']}", "id": r["id"], "name": r["name"], "kind": r["kind"], "tools": r["tools"], "body": r["body"],
                  "settings": r["settings"], "status": r["status"], "version": r["version"], "builtin": False,
                  "source": "Your organisation", "created_by": r["created_by"], "approved_by": r["approved_by"],
                  "approved_at": r["approved_at"], "reason": r["reason"], "updated_at": r["updated_at"]} for r in org])
    names = {s["ref"]: s["name"] for s in skills}
    tools = []
    for t in TOOLS:
        st = settings.get(t["id"]) or {}
        tools.append({**t, "enabled": st.get("enabled", True), "content_skill": st.get("content_skill"),
                      "format_skill": st.get("format_skill"),
                      "content_name": names.get(st.get("content_skill") or "", None),
                      "format_name": names.get(st.get("format_skill") or "", None) or ("Storyline (default)" if "format" in t["slots"] else None),
                      "changed_by": st.get("by_user"), "changed_at": st.get("at"), "reason": st.get("reason")})
    prompts = []
    mods = set(tenant.modules or ())
    for key, f in _prompt_files().items():
        mod = f.get("module")
        o = overrides.get(key)
        prompts.append({"key": key, "name": _prompt_name(key), "source": f["source"],
                        "in_use": mod is None or mod in mods, "used_by": _used_by(key), "overridden": bool(o),
                        "version": o["version"] if o else 0, "by": o["by_user"] if o else None, "at": o["at"] if o else None,
                        "reason": o["reason"] if o else None, **_revision_state(tenant.tenant_id, key)})
    # duplicates and orphans flagged, never hidden (screen audit 20 Nov 2026: "Optimization advisor" ×3, "Target
    # advisor" and "Targets advisor", many "Used by —"): same name once plurals and case are set aside
    def norm(n: str) -> str:
        return " ".join(w.rstrip("s") for w in str(n).lower().replace("_", " ").split())

    by_name: dict[str, list[str]] = {}
    for pr in prompts:
        by_name.setdefault(norm(pr["name"]), []).append(pr["key"])
    for pr in prompts:
        pr["duplicates"] = [k for k in by_name[norm(pr["name"])] if k != pr["key"]]
        pr["orphan"] = not pr["used_by"]
    return {"organisation": tenant.display_name, "tools": tools, "skills": skills, "prompts": prompts,
            "capabilities": _capabilities(tenant.tenant_id),
            "coming_soon": coming_soon_library(),
            "format_fields": FORMAT_FIELDS, "format_defaults": FORMAT_DEFAULTS}


def _revision_state(tenant_id: str, key: str) -> dict[str, Any]:
    """The governed state of a prompt for the Admin list: active revision, open drafts, critical / locked."""
    from auto_ontology.server.ai_governance import revisions  # noqa: PLC0415

    try:
        a = revisions.alias(tenant_id, key)
        with revisions.conn() as c:
            n = c.execute("SELECT count(*) FILTER (WHERE status IN ('draft','tested','in_review','approved')) AS open, "
                          "count(*) AS total FROM prompt_revision WHERE tenant_id=%s AND prompt_key=%s",
                          (tenant_id, key)).fetchone()
        active = revisions.get(tenant_id, a["revision_id"]) if a and a.get("revision_id") else None
        return {"critical": key in revisions.critical_keys(), "locked": key in revisions.LOCKED_KEYS,
                "agents": revisions.agents_using(key), "active_revision": active["revision"] if active else None,
                "active_revision_id": active["id"] if active else None,
                "active_sha256": active["body_sha256"] if active else None,
                "open_revisions": int(n["open"] or 0), "revisions": int(n["total"] or 0)}
    except Exception:  # noqa: BLE001 — the list still loads
        logger.warning("prompt revision state unreadable", exc_info=True)
        return {"critical": None, "locked": None, "agents": [], "active_revision": None, "active_revision_id": None,
                "active_sha256": None, "open_revisions": 0, "revisions": 0}


def _capabilities(tenant_id: str) -> list[dict[str, Any]]:
    """The Chief of Staff harness capabilities (data.sql_read, knowledge.*, ontology.search, finance.verify) with their rules,
    limits, status and this organisation's usage — read from the gateway itself (harness/admin_view.py)."""
    try:
        from auto_ontology.harness.admin_view import catalogue  # noqa: PLC0415

        return catalogue(tenant_id)
    except Exception:  # noqa: BLE001 — the tools page still loads
        logger.exception("harness capabilities unreadable")
        return []


def prompt_detail(tenant: tenancy.Tenant, key: str) -> dict[str, Any]:
    f = _prompt_files().get(key)
    if not f:
        raise HTTPException(404, "No such prompt.")
    default = f["path"].read_text()
    o = _override(tenant.tenant_id, key)
    return {"key": key, "default": default, "text": o["body"] if o else default, "overridden": bool(o),
            "version": o["version"] if o else 0, "by": o["by_user"] if o else None, "at": o["at"] if o else None,
            "reason": o["reason"] if o else None, "used_by": _used_by(key), "source": f["source"]}


# ----------------------------------------------------------------------------------------------- changes


class PromptIn(BaseModel):
    text: str | None = Field(None, max_length=40_000, description="The organisation's version; null reverts to the shipped prompt")
    reason: str


def set_prompt(tenant: tenancy.Tenant, uid: str, key: str, body: PromptIn) -> dict[str, Any]:
    """The legacy one-step override (kept for non-critical prompts). A decision-critical or locked prompt only changes
    through a reviewed revision: an override would be shown in Admin while Work never ran it (Step 03 §2.1, AR-09)."""
    from auto_ontology.server.ai_governance import revisions  # noqa: PLC0415

    reason = _reason(body.reason)
    f = _prompt_files().get(key)
    if not f:
        raise HTTPException(404, "No such prompt.")
    if key in revisions.LOCKED_KEYS:
        raise HTTPException(422, "The platform security policy is locked: organisations cannot change it.")
    if key in revisions.critical_keys() and body.text is not None:
        raise HTTPException(409, "This prompt drives a decision-critical agent: write a new revision, test it and have "
                                 "another administrator approve and activate it (Admin → Prompts → Revisions).")
    _ensure()
    with _conn() as c:
        if body.text is None or body.text.strip() == f["path"].read_text().strip():
            c.execute("DELETE FROM org_prompt_override WHERE tenant_id=%s AND key=%s", (tenant.tenant_id, key))
            _audit(c, tenant.tenant_id, uid, "prompt_reverted", key, {}, reason)
        else:
            if len(body.text.strip()) < 20:
                raise HTTPException(422, "A prompt this short cannot instruct the model; write at least a sentence or two.")
            c.execute("""INSERT INTO org_prompt_override (tenant_id, key, body, by_user, reason) VALUES (%s,%s,%s,%s,%s)
                         ON CONFLICT (tenant_id, key) DO UPDATE SET body=EXCLUDED.body, version=org_prompt_override.version+1,
                         by_user=EXCLUDED.by_user, at=now(), reason=EXCLUDED.reason""",
                      (tenant.tenant_id, key, body.text.strip(), uid, reason))
            _audit(c, tenant.tenant_id, uid, "prompt_changed", key, {"chars": len(body.text)}, reason)
    return prompt_detail(tenant, key)


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class SkillIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    kind: Literal["content", "format"]
    tools: list[str] = Field(min_length=1)
    body: str = Field("", max_length=20_000)
    settings: dict[str, Any] = {}
    reason: str


def _clean_settings(kind: str, s: dict[str, Any]) -> dict[str, Any]:
    if kind != "format":
        return {}
    out = {}
    for k, default in FORMAT_DEFAULTS.items():
        v = s.get(k, default)
        if isinstance(default, bool):
            out[k] = bool(v)
        elif k in ("accent", "accent_soft"):
            if not isinstance(v, str) or not _HEX.match(v):
                raise HTTPException(422, f"{FORMAT_FIELDS[k]}: a colour like #5A00DB.")
            out[k] = v.upper()
        else:
            out[k] = str(v)[:40] or default
    return out


def save_skill(tenant: tenancy.Tenant, uid: str, body: SkillIn, sid: int | None = None) -> dict[str, Any]:
    """Create or change an organisation skill. A change makes it a draft again: it needs a new approval."""
    reason = _reason(body.reason)
    tools = [t for t in body.tools if t in TOOL_IDS]
    if not tools:
        raise HTTPException(422, "Choose the tool(s) this skill is for.")
    for t in tools:
        if body.kind not in next(x for x in TOOLS if x["id"] == t)["slots"]:
            raise HTTPException(422, f"{next(x for x in TOOLS if x['id'] == t)['title']} takes no {body.kind} skill.")
    if body.kind == "content" and len(body.body.strip()) < 20:
        raise HTTPException(422, "Write the instruction (at least a sentence).")
    settings = _clean_settings(body.kind, body.settings)
    _ensure()
    with _conn() as c:
        if sid is None:
            r = c.execute("""INSERT INTO org_skill (tenant_id, name, kind, tools, body, settings, created_by, reason)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                          (tenant.tenant_id, body.name.strip(), body.kind, tools, body.body.strip(), json.dumps(settings), uid, reason)).fetchone()
            _audit(c, tenant.tenant_id, uid, "skill_created", f"org:{r['id']}", {"name": r["name"], "kind": r["kind"]}, reason)
        else:
            old = c.execute("SELECT * FROM org_skill WHERE id=%s AND tenant_id=%s", (sid, tenant.tenant_id)).fetchone()
            r = c.execute("""UPDATE org_skill SET name=%s, kind=%s, tools=%s, body=%s, settings=%s, status='draft', version=version+1,
                             updated_at=now(), approved_by=NULL, approved_at=NULL, reason=%s WHERE id=%s AND tenant_id=%s RETURNING *""",
                          (body.name.strip(), body.kind, tools, body.body.strip(), json.dumps(settings), reason, sid, tenant.tenant_id)).fetchone()
            if not r:
                raise HTTPException(404, "No such skill in your organisation.")
            _audit(c, tenant.tenant_id, uid, "skill_changed", f"org:{sid}", {"version": r["version"]}, reason)
    # a version of the skill (owner, 20 Nov 2026: "a git version for agents, tools and skills")
    from auto_ontology.server import versions  # noqa: PLC0415

    prior = old if sid is not None else None
    versions.record(tenant.tenant_id, f"skill:org:{r['id']}",
                    {f: {"before": (prior or {}).get(f), "after": r.get(f)} for f in ("name", "kind", "tools", "body", "settings")},
                    uid, reason)
    return library_view(tenant)


class DecisionIn(BaseModel):
    decision: Literal["approve", "retire", "draft"]
    reason: str


def decide_skill(tenant: tenancy.Tenant, uid: str, sid: int, body: DecisionIn) -> dict[str, Any]:
    reason = _reason(body.reason)
    status = {"approve": "approved", "retire": "retired", "draft": "draft"}[body.decision]
    _ensure()
    with _conn() as c:
        r = c.execute("""UPDATE org_skill SET status=%s, approved_by=CASE WHEN %s='approved' THEN %s ELSE NULL END,
                         approved_at=CASE WHEN %s='approved' THEN now() ELSE NULL END, reason=%s, updated_at=now()
                         WHERE id=%s AND tenant_id=%s RETURNING *""",
                      (status, status, uid, status, reason, sid, tenant.tenant_id)).fetchone()
        if not r:
            raise HTTPException(404, "No such skill in your organisation.")
        if status != "approved":
            # a tool cannot keep using a skill that is no longer approved
            c.execute("UPDATE org_tool_setting SET content_skill=NULL WHERE tenant_id=%s AND content_skill=%s", (tenant.tenant_id, f"org:{sid}"))
            c.execute("UPDATE org_tool_setting SET format_skill=NULL WHERE tenant_id=%s AND format_skill=%s", (tenant.tenant_id, f"org:{sid}"))
        _audit(c, tenant.tenant_id, uid, f"skill_{status}", f"org:{sid}", {"name": r["name"]}, reason)
    return library_view(tenant)


class ToolIn(BaseModel):
    enabled: bool | None = None
    content_skill: str | None = None
    format_skill: str | None = None
    reason: str


def _set_capability(tenant: tenancy.Tenant, uid: str, tool_id: str, body: ToolIn, reason: str) -> dict[str, Any]:
    """Switch a harness capability off (or back on) for the organisation. Only ``enabled`` can change: no skills, and
    no rule can be loosened here — switched on, the flags and the chat-only SQL rule (ADR-14) still apply."""
    from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

    cap = tool_id[4:]
    if cap not in {s.id for s in gateway().specs()}:
        raise HTTPException(404, "No such capability.")
    if body.content_skill is not None or body.format_skill is not None:
        raise HTTPException(422, "A capability takes no skills; it can only be switched off or on.")
    if body.enabled is None:
        raise HTTPException(422, "Say whether the capability is on or off.")
    _ensure()
    with _conn() as c:
        c.execute("""INSERT INTO org_tool_setting (tenant_id, tool_id, enabled, by_user, reason) VALUES (%s,%s,%s,%s,%s)
                     ON CONFLICT (tenant_id, tool_id) DO UPDATE SET enabled=EXCLUDED.enabled, by_user=EXCLUDED.by_user,
                     at=now(), reason=EXCLUDED.reason""", (tenant.tenant_id, tool_id, body.enabled, uid, reason))
        _audit(c, tenant.tenant_id, uid, "capability_switched", tool_id, {"enabled": body.enabled}, reason)
    return library_view(tenant)


def set_tool(tenant: tenancy.Tenant, uid: str, tool_id: str, body: ToolIn) -> dict[str, Any]:
    reason = _reason(body.reason)
    if tool_id.startswith("cap:"):
        return _set_capability(tenant, uid, tool_id, body, reason)
    t = next((x for x in TOOLS if x["id"] == tool_id), None)
    if not t:
        raise HTTPException(404, "No such tool.")
    if t.get("fixed") and body.enabled is False:
        raise HTTPException(422, f"{t['title']} is part of the admin console and stays on.")
    cur = tool_setting(tenant.tenant_id, tool_id)
    new = {"enabled": cur["enabled"] if body.enabled is None else body.enabled,
           "content_skill": cur.get("content_skill"), "format_skill": cur.get("format_skill")}
    for slot in ("content", "format"):
        ref = getattr(body, f"{slot}_skill")
        if ref is None:
            continue
        if ref == "":
            new[f"{slot}_skill"] = None
            continue
        if slot not in t["slots"]:
            raise HTTPException(422, f"{t['title']} takes no {slot} skill.")
        s = skill(tenant.tenant_id, ref)
        if not s or s["kind"] != slot or tool_id not in (s.get("tools") or []):
            raise HTTPException(422, f"That is not an approved {slot} skill for {t['title']}.")
        new[f"{slot}_skill"] = ref
    _ensure()
    with _conn() as c:
        c.execute("""INSERT INTO org_tool_setting (tenant_id, tool_id, enabled, content_skill, format_skill, by_user, reason)
                     VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, tool_id) DO UPDATE SET enabled=EXCLUDED.enabled,
                     content_skill=EXCLUDED.content_skill, format_skill=EXCLUDED.format_skill, by_user=EXCLUDED.by_user, at=now(),
                     reason=EXCLUDED.reason""",
                  (tenant.tenant_id, tool_id, new["enabled"], new["content_skill"], new["format_skill"], uid, reason))
        _audit(c, tenant.tenant_id, uid, "tool_changed", tool_id, new, reason)
    from auto_ontology.server import versions  # noqa: PLC0415

    versions.record(tenant.tenant_id, f"tool:{tool_id}", {f: {"before": cur.get(f), "after": new[f]} for f in new}, uid, reason)
    return library_view(tenant)


# ----------------------------------------------------------------------------------------------- routes


@router.get("/packs/admin/library")
async def get_library(request: Request) -> dict[str, Any]:
    """Administrators: the organisation's tools, skills and prompts."""
    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(library_view, tenant)


@router.get("/packs/admin/library/prompts/{key:path}")
async def get_prompt(key: str, request: Request) -> dict[str, Any]:
    tenant, _ = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(prompt_detail, tenant, key)


@router.put("/packs/admin/library/prompts/{key:path}")
async def put_prompt(key: str, body: PromptIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(set_prompt, tenant, uid, key, body)


@router.post("/packs/admin/library/skills")
async def post_skill(body: SkillIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(save_skill, tenant, uid, body, None)


@router.put("/packs/admin/library/skills/{sid}")
async def put_skill(sid: int, body: SkillIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(save_skill, tenant, uid, body, sid)


@router.post("/packs/admin/library/skills/{sid}/decision")
async def post_decision(sid: int, body: DecisionIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(decide_skill, tenant, uid, sid, body)


@router.put("/packs/admin/library/tools/{tool_id}")
async def put_tool(tool_id: str, body: ToolIn, request: Request) -> dict[str, Any]:
    tenant, uid = await run_in_threadpool(_admin, request)
    return await run_in_threadpool(set_tool, tenant, uid, tool_id, body)
