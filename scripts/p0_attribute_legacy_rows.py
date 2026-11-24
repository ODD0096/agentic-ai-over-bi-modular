"""Give rows from before the organisation boundary their organisation (roadmap spec 0.3).

Spec 0.3 added ``tenant_id`` to the frontend's acronyms, prompts and conversation analytics; every read is now
scoped to the caller's organisation, so a row without one is shown to nobody. This script fills that new column
for the old rows, once, and changes nothing else:

- ``conversation_analytics``: the organisation each asker is assigned to (``platform_store.user_tenant``); a row
  whose asker has no organisation stays without one;
- ``acronyms`` and ``prompts`` (the SQL agent's glossary and instructions) carry no author, so they are given to the
  organisation named with ``--unowned-to``, and only when it is named. Read the rows first (the dry run prints them).

Dry run by default; ``--apply`` writes. Reads POSTGRES_* like the backend.

    python scripts/p0_attribute_legacy_rows.py                       # what would change
    python scripts/p0_attribute_legacy_rows.py --unowned-to <tenant_id> --apply
"""

from __future__ import annotations

import argparse
import sys

import psycopg

from auto_ontology.infra.postgres import FRONTEND_SCHEMA, get_postgres_connection_string
from auto_ontology.server import tenancy


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--unowned-to", help="organisation (tenant_id) that gets the old acronyms and prompts")
    ap.add_argument("--apply", action="store_true", help="write (default: only report)")
    args = ap.parse_args(argv)

    tenants = {t.tenant_id for t in tenancy.all_tenants()}
    if args.unowned_to and args.unowned_to not in tenants:
        print(f"Unknown organisation {args.unowned_to!r}; known: {', '.join(sorted(tenants))}", file=sys.stderr)
        return 2
    with psycopg.connect(tenancy._dsn(tenancy.DB)) as c:
        assigned = dict(c.execute("SELECT user_id, tenant_id FROM user_tenant").fetchall())

    with psycopg.connect(get_postgres_connection_string()) as conn:
        cur = conn.cursor()
        rows = cur.execute(
            f"SELECT user_id, count(*) FROM {FRONTEND_SCHEMA}.conversation_analytics WHERE tenant_id IS NULL "
            "GROUP BY user_id").fetchall()
        for user_id, n in rows:
            tid = assigned.get(user_id)
            print(f"analytics: {n} row(s) of user {user_id[:6]}… -> {tid or '(no organisation: left as is)'}")
            if tid and args.apply:
                cur.execute(f"UPDATE {FRONTEND_SCHEMA}.conversation_analytics SET tenant_id = %s "
                            "WHERE tenant_id IS NULL AND user_id = %s", (tid, user_id))
        for table, label in (("acronyms", "name"), ("prompts", "left(content, 60)")):
            for (text,) in cur.execute(f"SELECT {label} FROM {FRONTEND_SCHEMA}.{table} WHERE tenant_id IS NULL"):
                print(f"{table}: {text!r} -> {args.unowned_to or '(not given: left as is)'}")
            if args.unowned_to and args.apply:
                cur.execute(f"UPDATE {FRONTEND_SCHEMA}.{table} SET tenant_id = %s WHERE tenant_id IS NULL",
                            (args.unowned_to,))
        if args.apply:
            conn.commit()
            print("written")
        else:
            print("dry run: nothing written (add --apply)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
