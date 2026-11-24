"""Bring the bank's earlier custom dashboards (OpenUI pages composed live on the retired credit-risk page, stored in
ecl_narrator.custom_dashboard) back as dashboards of one person on the shared engine: one dashboard each, holding the
original page as one full-width tile (source "openui"). Idempotent: a dashboard already restored is skipped.

    docker compose exec -T auto-ontology python - [owner email] < dev_tools/restore_ecl_custom_dashboards.py
"""

import json
import os
import sys
import uuid

import psycopg
from psycopg.rows import dict_row

from auto_ontology.server import tenancy

TENANT = "sahra_gulf_bank"
owner_email = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("AUTO_ONTOLOGY_ADMIN_EMAIL", "")).strip().lower()
with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology")), row_factory=dict_row) as c:
    u = c.execute('SELECT id FROM frontend."user" WHERE lower(email)=%s', (owner_email,)).fetchone()
if not u:
    sys.exit(f"No account {owner_email!r}")
with psycopg.connect(tenancy._dsn("ecl_narrator"), row_factory=dict_row) as c:
    old = c.execute("SELECT id, name, prompt, source FROM custom_dashboard ORDER BY id").fetchall()
with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row, autocommit=True) as c:
    have = {r["title"] for r in c.execute("SELECT title FROM user_dashboard WHERE tenant_id=%s AND owner_id=%s", (TENANT, u["id"]))}
    for d in old:
        if not (d["source"] or "").strip() or d["name"] in have:
            print(f"skip {d['name']}")
            continue
        tile = {"key": uuid.uuid4().hex[:12], "source": "openui", "title": d["name"], "question": d["prompt"],
                "program": d["source"], "tool": "ecl_dataset"}
        c.execute("INSERT INTO user_dashboard (tenant_id, owner_id, title, tiles) VALUES (%s, %s, %s, %s)",
                  (TENANT, u["id"], d["name"], json.dumps([tile])))
        print(f"restored {d['name']}")
