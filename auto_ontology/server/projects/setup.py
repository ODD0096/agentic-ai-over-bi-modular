"""Setting up the Planning & Performance templates for an organisation (Step 04; owner decision 13 Nov 2026).

The legacy ``fpa_w01…w07`` templates are retired on the demo organisations. The canonical project wizard starts the
rebuilt templates (``modules/budgeting_fpa/processes/PP*.yaml``), which an organisation
adopts and publishes through Work's own templates flow (``templates.adopt`` → ``templates.publish``): an administrator
of the organisation, with ``process:configure`` and ``process:publish``, an audited ``template_published`` event and
an immutable version. Idempotent: an already published template is left as it is.

The annual budget cycle (key W01) opens with the 3-step "Set financial targets" process ``pp_targets_fy`` (Step 06,
owner decision 13 Nov 2026). The earlier six-stage copy ``pp_w01_annual_budget`` is removed from the module and retired
on organisations that published it with ``auto_ontology.server.projects.retire_pp_w01``.

    uv run python -m auto_ontology.server.projects.setup <tenant_id> <admin_user_id>
"""

from __future__ import annotations

import sys
from typing import Any

from auto_ontology.server.work import store as wstore
from auto_ontology.server.work import templates

MODULE = "budgeting_fpa"
#: canonical key → (template code, module file)
PP_TEMPLATES = {
    "W01": ("pp_targets_fy", "PP_targets_fy.yaml"),
    # Step 07: budget submissions get their own process (owner decision 13 Nov 2026: one process at a time)
    "W01S": ("pp_budget_submissions_fy", "PP_budget_submissions_fy.yaml"),
}
NOTES = {
    "W01": "Planning & Performance: the annual budget cycle's target-setting process (Step 06, 3 steps).",
    "W01S": "Planning & Performance: the annual budget cycle's budget submissions (Step 07: open, collect, G2, "
    "calculate, G3).",
}


def status(tenant_id: str) -> dict[str, dict[str, Any]]:
    """Per canonical key: the template row (code, status, latest version) or None."""
    out: dict[str, dict[str, Any]] = {}
    for key, (code, _file) in PP_TEMPLATES.items():
        out[key] = wstore.q(
            "SELECT id, code, status, latest_version_id FROM process_template WHERE tenant_id=%s AND code=%s",
            (tenant_id, code),
            one=True,
        )
    return out


def ensure_published(tenant_id: str, admin_id: str) -> dict[str, str]:
    """Adopt and publish each Planning & Performance template the organisation does not have active yet."""
    done: dict[str, str] = {}
    for key, (code, file) in PP_TEMPLATES.items():
        row = status(tenant_id)[key]
        if row and row["status"] == "active" and row["latest_version_id"]:
            done[key] = "already active"
            continue
        if not row:
            row = templates.adopt(tenant_id, admin_id, MODULE, file)
        t = templates.get_template(tenant_id, row["id"])
        templates.publish(
            tenant_id,
            admin_id,
            t["id"],
            NOTES[key],
            t["draft_rev"],
        )
        done[key] = "published"
    return done


if __name__ == "__main__":  # pragma: no cover — an operator's setup step
    if len(sys.argv) != 3:
        sys.exit(
            "usage: python -m auto_ontology.server.projects.setup <tenant_id> <admin_user_id>"
        )
    print(ensure_published(sys.argv[1], sys.argv[2]))  # noqa: T201
