"""An approval as one object: the facts a person needs to decide it in place (screen audit 20 Nov 2026, priority 5).

Every screen that shows an approval or decision step (Home's decision card, the Work board, a workspace's open
tasks) shows the same item with the same facts, read here from the rows that already govern it — nothing is typed for
the page and nothing is computed beyond a comparison:

- the **requester**: the person who started the process (``process_instance.started_by``);
- the **amount** and its unit: the setup field an authority check of the template reads (``field_within``), its unit
  from the setup form's title for that field (e.g. "Amount (USD m)");
- the **limit**: that check's ``max``, the authority of the person whose step leads to the check, and who decides
  above it (the step the check routes to when it does not pass);
- the **routes** the current step offers, so the decision is taken in place through the existing decision API
  (``POST /work/items/{id}/decision``, with its required rationale). Agents never decide.
"""

from __future__ import annotations

import re
from typing import Any

from . import permissions, store

DECIDABLE = ("approval", "decision")
_UNIT = re.compile(r"^(?P<label>.*?)\s*\((?P<unit>[^)]+)\)\s*$")


def _role_label(step: dict[str, Any] | None) -> str | None:
    role = ((step or {}).get("assignee") or {}).get("role")
    return permissions.ROLES.get(role or "", {}).get("label") or role


def facts(
    proc: dict[str, Any],
    defn: dict[str, Any],
    step_key: str | None,
    names: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """The approval facts of one process step. Pure: ``proc`` (with ``setup`` and ``started_by``), the template
    ``defn`` (``steps``, ``instance_setup``) and the people by id."""
    steps = {s.get("key"): s for s in defn.get("steps") or []}
    setup = proc.get("setup") or {}
    props = ((defn.get("instance_setup") or {}).get("form") or {}).get(
        "properties"
    ) or {}
    starter = proc.get("started_by")
    out: dict[str, Any] = {
        "requester": {
            "id": starter,
            "name": (names.get(starter or "") or {}).get("name"),
        }
        if starter
        else None,
        "request_id": setup.get("request_id"),
        "request_type": setup.get("request_type"),
        "from_line": setup.get("from_line"),
        "to_line": setup.get("to_line"),
        "process_id": proc.get("id"),
        "process_title": proc.get("title"),
        "routes": [
            {"key": r.get("key"), "title": r.get("title")}
            for r in (steps.get(step_key) or {}).get("routes") or []
        ],
        "amount": None,
        "unit": None,
        "amount_label": None,
        "limit": None,
        "limit_holder": None,
        "above_limit": None,
        "decides_above": None,
        "basis": None,
    }
    for gk, g in steps.items():
        if g.get("type") != "GATE":
            continue
        for chk in g.get("checks") or []:
            if chk.get("name") != "field_within":
                continue
            field = str((chk.get("params") or {}).get("field") or "")
            limit = (chk.get("params") or {}).get("max")
            v = setup.get(field)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or limit is None:
                continue
            title = str((props.get(field) or {}).get("title") or field)
            m = _UNIT.match(title)
            # whose authority the check measures: the person whose step routes into it
            holder = next(
                (
                    s
                    for s in steps.values()
                    if (
                        any(r.get("next") == gk for r in s.get("routes") or [])
                        or (s.get("next") == gk and s.get("type") != "START")
                    )
                ),
                None,
            )
            above = steps.get(g.get("on_failure") or "")
            out.update(
                {
                    "amount": float(v),
                    "unit": m.group("unit") if m else None,
                    "amount_label": m.group("label") if m else title,
                    "limit": float(limit),
                    "limit_holder": _role_label(holder),
                    "above_limit": float(v) > float(limit),
                    "decides_above": _role_label(above),
                    "basis": f"Amount from the request's setup; limit from the template's authority check "
                    f"“{g.get('title') or gk}” (at most {float(limit):g}).",
                }
            )
            return out
    return out


def enrich(
    tenant_id: str, rows: list[dict[str, Any]], names: dict[str, dict[str, Any]]
) -> None:
    """Add ``approval`` (the facts above) to every decision or approval step among ``rows``, in one read."""
    want = [
        r
        for r in rows
        if r.get("type") in DECIDABLE
        and r.get("step_instance_id")
        and r.get("process_id")
    ]
    if not want:
        return
    got = store.q(
        """SELECT s.id AS step_id, s.step_key, p.id, p.title, p.setup, p.started_by, v.definition
                       FROM process_step_instance s
                       JOIN process_instance p ON p.tenant_id=s.tenant_id AND p.id=s.process_id
                       JOIN process_template_version v ON v.tenant_id=p.tenant_id AND v.id=p.template_version_id
                      WHERE s.tenant_id=%s AND s.id = ANY(%s)""",
        (tenant_id, [r["step_instance_id"] for r in want]),
    )
    by_step = {g["step_id"]: g for g in got}
    for r in want:
        g = by_step.get(r["step_instance_id"])
        if g:
            r["approval"] = facts(g, g["definition"] or {}, g["step_key"], names)
