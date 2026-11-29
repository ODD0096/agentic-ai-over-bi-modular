"""The harness capabilities as Admin → Tools shows them: what each does, when it may run, limits, status and usage.

Everything is read from the gateway's own registry and rules, so the page cannot describe a policy the gateway does
not enforce. Usage comes from the call ledger for the caller's organisation only, and is payload-free like the ledger:
counts and a time, never inputs, outputs or message text.

An administrator can switch a capability off for the organisation (``org_tool_setting`` with tool id
``cap:<capability id>``); the gateway refuses it with that reason. Switching it on again only removes that refusal:
the flags, the chat-only SQL rule (ADR-14), access control and every other check still apply. The SQL rule itself is
code and is shown as fixed.
"""

from __future__ import annotations

import logging
from typing import Any, get_args

from auto_ontology.harness import flags
from auto_ontology.harness.contracts import InvocationOrigin

logger = logging.getLogger(__name__)

TOOL_PREFIX = "cap:"

# Plain words per capability. Limits are filled in from the code's own constants below.
PLAIN: dict[str, dict[str, str]] = {
    "data.sql_read": {
        "title": "SQL engine",
        "what": "Runs one read-only SQL query on your organisation's own databases and returns the rows, with the "
        "query and the data version as evidence. It never writes, and never reads system tables or another "
        "organisation's data.",
        "when": "Only for your own chat question about the data (ADR-14): a message you typed in the chat that is "
        "about the data, while that chat turn is open.",
    },
    "ontology.search": {
        "title": "Semantic layer search",
        "what": "Finds the tables, columns and business definitions in your organisation's semantic layer that match "
        "a question.",
        "when": "Whenever the harness is on, for any signed-in user of the organisation.",
    },
    "knowledge.search": {
        "title": "Document search",
        "what": "Searches your organisation's documents and returns cited passages (title, section, version). It "
        "declines to answer when the evidence is too weak, and flags passages that try to instruct an AI.",
        "when": "When document knowledge is switched on; each person only gets documents their access allows.",
    },
    "knowledge.fetch_evidence": {
        "title": "Open a cited passage",
        "what": "Opens one cited passage again, checking the person's access at that moment.",
        "when": "When document knowledge is switched on, for a passage the person may still see.",
    },
    "finance.verify": {
        "title": "Finance verification",
        "what": "Recomputes every figure of an answer from the query results of the same run and labels it "
        "verified, partly verified, needs review or rejected. No AI takes part; only verified may be shown as "
        "verified.",
        "when": "Whenever the harness is on; it only checks results this run already produced.",
    },
    "metric.read": {
        "title": "Metric definitions",
        "what": "Reads your organisation's registered metric definitions (name, unit, owner, version) for the Chief of Staff.",
        "when": "When the Chief of Staff is on (Admin → Agents → Chief of Staff).",
    },
    "variance.read": {
        "title": "Variances",
        "what": "Reads the FP&A cockpit's variances exactly as the Performance & Variance dashboard shows them, with "
        "the comparison's plan version, coverage and checks, for the person's own access.",
        "when": "When the Chief of Staff is on and your organisation uses the FP&A cockpit.",
    },
    "brain.read": {
        "title": "Company Brain",
        "what": "Reads certified business facts — accepted variances, approved forecasts and the released outlook — "
        "with their certification, source and version, for the person's own module access and FP&A scope. A fact "
        "the person may not read is not found.",
        "when": "When the Chief of Staff is on.",
    },
    "fpa.plan.read": {
        "title": "Financial plan",
        "what": "Reads the three-statement plan the dashboards show (version and why, KPIs, statements, engine checks) "
        "for the person's own FP&A scope, with the input hash and whether the result is verified. Never saves or "
        "releases a plan.",
        "when": "When the Chief of Staff is on and your organisation's ledger is mapped for the planning engine.",
    },
    "forecast.read": {
        "title": "Forecasts",
        "what": "Reads your organisation's approved forecasts: the latest approved run per prediction, with its band.",
        "when": "When the Chief of Staff is on; official runs only unless Admin → Agents → Forecast allows more.",
    },
    "scenario.preview": {
        "title": "Scenario what-if",
        "what": "Computes a what-if on the driver model with the drivers the person names. Nothing is saved; the "
        "what-if is written to the audit trail.",
        "when": "When the Chief of Staff is on and your organisation uses the FP&A cockpit; drivers within the limit set "
        "in Admin → Agents → Scenario.",
    },
    "memory.read": {
        "title": "Memories",
        "what": "Reads the person's own and the organisation's active memories, shown to the person as a step.",
        "when": "When the Chief of Staff is on and memories are on (Admin → Memory).",
    },
    "sidekick.propose": {
        "title": "Chief of Staff drafts",
        "what": "Records a draft task, dashboard, memory or document for the person; nothing is created until they "
        "press Keep, and then as their own action.",
        "when": "When the Chief of Staff is on; each kind has its own switch in Admin → Agents.",
    },
    "web.search": {
        "title": "Web search",
        "what": "Searches the web in the model's own web mode for market context, with its sources. Never used as a "
        "figure about your organisation.",
        "when": "When the Chief of Staff is on, web search is on for the organisation and in the person's own settings.",
    },
}


def _limits(spec: Any, gw: Any) -> list[str]:
    from auto_ontology.harness import capabilities as caps  # noqa: PLC0415
    from auto_ontology.harness.sql_guard import MAX_RESULT_BYTES  # noqa: PLC0415

    out = [f"Timeout {int(spec.timeout_s)} s per call"]
    lim = gw.limits
    if spec.chat_data_turn_only:
        out += [
            f"At most {lim['calls_per_chat_turn']} calls per chat turn",
            f"A chat turn closes after the answer, or after {lim['chat_turn_minutes']} minutes",
            f"At most {caps.MAX_ROWS} rows and {MAX_RESULT_BYTES // (1024 * 1024)} MB per query",
            f"Query time limit {int(caps.SQL_TIMEOUT_S)} s",
        ]
    if spec.id == "knowledge.search":
        try:
            from auto_ontology.harness.rag.search import abstention_rule  # noqa: PLC0415

            r = abstention_rule()
            out += [
                "At most 10 passages per search",
                f"Declines below similarity {r.floor:.2f}; between {r.floor:.2f} and {r.sure:.2f} only with "
                f"{r.min_overlap:.0%} of the question's words in a passage",
            ]
        except Exception:  # noqa: BLE001
            logger.debug("abstention rule unreadable", exc_info=True)
    out.append(
        f"At most {lim['concurrent_per_organisation']} calls at once per organisation"
    )
    return out


def _status(spec: Any, gw: Any, tenant_id: str) -> tuple[str, str]:
    """(state, reason): on, off (a flag), not_configured (with the reason), switched_off (Admin)."""
    if not flags.harness_enabled():
        return (
            "off",
            "The harness is switched off on this server (FRONTIER_HARNESS_ENABLED).",
        )
    try:
        allowed = gw.org_allows(tenant_id, spec.id)
    except Exception:  # noqa: BLE001
        allowed = False
    if not allowed:
        return "switched_off", "Switched off for your organisation (Admin → Tools)."
    if spec.availability is not None:
        try:
            why = spec.availability(None)
        except Exception:  # noqa: BLE001
            why = "availability could not be checked"
        if why:
            state = "off" if "switched off" in why else "not_configured"
            return state, why[:1].upper() + why[1:] + ("" if why.endswith(".") else ".")
    return "on", "Available."


def usage(tenant_id: str) -> dict[str, dict[str, Any]]:
    """Per capability for this organisation: calls, denied calls and last use (payload-free)."""
    try:
        from psycopg import sql  # noqa: PLC0415

        from auto_ontology.harness.rag import store  # noqa: PLC0415

        store.ensure_ledger()
        with store.connect() as conn:
            rows = conn.execute(
                sql.SQL(
                    "SELECT capability_id, count(*), count(*) FILTER (WHERE status = 'denied'), max(created_at) "
                    "FROM {} WHERE tenant_id = %s GROUP BY capability_id"
                ).format(store.q("capability_call")),
                (tenant_id,),
            ).fetchall()
    except Exception:  # noqa: BLE001 — the page still shows the capabilities
        logger.warning("capability usage unreadable", exc_info=True)
        return {}
    return {
        r[0]: {
            "calls": int(r[1]),
            "denied": int(r[2]),
            "last_used": r[3].isoformat() if r[3] else None,
        }
        for r in rows
    }


def catalogue(
    tenant_id: str, *, gw: Any = None, used: dict[str, dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    if gw is None:
        from auto_ontology.harness.runtime import gateway  # noqa: PLC0415

        gw = gateway()
    used = usage(tenant_id) if used is None else used
    machine = [o for o in get_args(InvocationOrigin) if o != "user_chat_turn"]
    try:
        running = gw.running(tenant_id)  # on every server sharing the gateway state (spec 2.1)
    except Exception:  # noqa: BLE001
        logger.debug("running calls unreadable", exc_info=True)
        running = None
    out = []
    for spec in gw.specs():
        plain = PLAIN.get(spec.id, {})
        state, reason = _status(spec, gw, tenant_id)
        try:
            allowed = gw.org_allows(tenant_id, spec.id)
        except Exception:  # noqa: BLE001
            allowed = False
        out.append(
            {
                "id": spec.id,
                "tool_id": TOOL_PREFIX + spec.id,
                "title": plain.get("title", spec.id),
                "what": plain.get("what", spec.description),
                "authority": spec.authority,
                "when": plain.get("when", ""),
                "chat_only": spec.chat_data_turn_only,
                "refused_origins": machine if spec.chat_data_turn_only else [],
                "rule_fixed": spec.chat_data_turn_only,
                "limits": _limits(spec, gw),
                "status": state,
                "status_reason": reason,
                "enabled_for_organisation": allowed,
                "usage": used.get(
                    spec.id, {"calls": 0, "denied": 0, "last_used": None}
                ),
                "version": spec.version,
                "running_now_for_organisation": running,
            }
        )
    return out
