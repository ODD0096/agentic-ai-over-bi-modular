"""The B-04 transition to module deny-default (owner decision, 26 Nov 2026).

Before deny-default, a module nobody was granted was open to the whole organisation. This grants every enabled module
of every organisation that had no grant yet, by name, to each person who is a member now, so nobody loses access on
the day the switch starts. Modules that already name people or functions are left as they are; a person who joins
later gets no grant. Each grant is audited in ``org_admin_audit`` as ``module_access_migrated``.

    uv run python -m dev_tools.module_access_transition            # what it would grant (no change)
    uv run python -m dev_tools.module_access_transition --apply    # grant it, once
"""

from __future__ import annotations

import argparse
import json

from auto_ontology.server import tenancy
from auto_ontology.server.packs import admin

ACTOR = "system:b04-transition"
REASON = "B-04 deny-default: current members keep the access they had (owner decision 26 Nov 2026)"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write the grants (default: only report them)")
    args = ap.parse_args()
    tenancy.ensure()
    report = []
    for t in tenancy.all_tenants():
        for g in admin.grant_current_members(t.tenant_id, ACTOR, REASON, dry_run=not args.apply):
            report.append({"tenant_id": t.tenant_id, "module_id": g["module_id"], "people": len(g["people"])})
    print(json.dumps({"applied": args.apply, "grants": report}, indent=2))


if __name__ == "__main__":
    main()
