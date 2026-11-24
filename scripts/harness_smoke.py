"""Local end-to-end smoke for the harness (Loop C): the full app in this process with the flags on, real users and
tenants, fixture documents in a throw-away schema that is dropped at the end. Never touches the running app.

Run inside the app image on the compose network (needs POSTGRES_* and EMBED_/RERANK_ env), e.g.:
    docker run -i --rm --network auto-ontology_default --add-host host.docker.internal:host-gateway \
      --env-file pg.env --env-file ai.env -v "$PWD":/app -w /app --entrypoint /opt/venv/bin/python \
      auto-ontology-test:harness - < scripts/harness_smoke.py
"""

import dataclasses
import os
import re
import sys
import time

os.environ.update(
    FRONTIER_HARNESS_ENABLED="1",
    FRONTIER_HARNESS_RAG_ENABLED="1",
    FRONTIER_HARNESS_RAG_SCHEMA="harness_rag_smoke",
    # the second API process shares the Postgres server with the running app (max_connections 100): no background
    # schedulers or workers (the running app already runs them) and small pools
    ECL_AGENT_TASKS_WORKER="0",
    ECL_AUTOMATION_SCHEDULER="0",
    PACK_REPORT_SCHEDULER="0",
    AI_REFRESH="0",
    AUTO_ONTOLOGY_VDB_POOL_SIZE="2",
    AUTO_ONTOLOGY_PG_POOL_SIZE="2",
)
import psycopg
from auto_ontology.infra.postgres import get_postgres_connection_string as dsn


def one(sql, db=None):
    d = dsn() if db is None else dsn().rsplit("/", 1)[0] + "/" + db
    with psycopg.connect(d) as c:
        return c.execute(sql).fetchone()


EU = one(
    "select user_id from user_tenant where tenant_id='demo_mena_energy_001' order by user_id limit 1",
    "platform_store",
)[0]
BU = one(
    "select user_id from user_tenant where tenant_id='sahra_gulf_bank' order by user_id limit 1",
    "platform_store",
)[0]
FAILED: list[str] = []
SERVER_ERRORS: list[str] = []


def check(label: str, ok: bool) -> None:
    """Record an expected outcome; the script exits 1 when any check fails."""
    print(("   OK   " if ok else "   FAIL ") + label)
    if not ok:
        FAILED.append(label)


try:
    from auto_ontology.harness.rag import fixtures

    r = fixtures.load(fixtures.DEMO_TENANTS, corpus=True)
    print(
        "LOAD", sorted({x["action"] for x in r}), sum(x["chunks"] for x in r), "chunks"
    )
    # The full app, served in this process: one set of connection pools (the shared Postgres server also serves
    # the running app, max_connections 100). Server errors come back as 500s and are counted from the log.
    import logging

    from fastapi.testclient import TestClient

    from auto_ontology.server.__main__ import create_app

    class _Count(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            if record.levelno >= logging.ERROR or record.exc_info:
                SERVER_ERRORS.append(record.getMessage()[:200])

    logging.getLogger().addHandler(_Count())
    c = TestClient(
        create_app(),
        base_url="http://smoke/api/harness/v1",
        raise_server_exceptions=False,
    )

    def H(u):  # noqa: N802
        from auto_ontology.server.identity import signed_headers

        return signed_headers(u)

    def js(resp):
        """The JSON body, or a failed-looking result when the server answered with something else (e.g. a 500)."""
        try:
            return resp.json()
        except ValueError:
            check(f"HTTP {resp.request.url.path} answered JSON", False)
            return {"status": f"http {resp.status_code}", "error": resp.text[:200], "output": None,
                    "policy": {"reason": None}, "duration_ms": None}  # fmt: skip

    def inv(u, body):
        return js(c.post("/invoke", headers=H(u), json=body))

    print(
        "== capabilities",
        [
            (x["id"], x["available"])
            for x in c.get("/capabilities", headers=H(EU)).json()
        ],
    )
    print("== no identity ->", c.get("/capabilities").status_code)
    # ADR-14: SQL only for the user's own chat question about the data. Over HTTP /invoke it is always refused;
    # the chat turn is opened in-process through the gateway, as the server's chat entry point will open it.
    r = inv(EU, {"capability_id": "data.sql_read", "input": {"sql": "select 1"}})
    print(
        "== sql over /invoke (not a chat turn) ->", r["status"], r["policy"]["reason"]
    )
    from auto_ontology.harness.identity import context_for_user, machine_context
    from auto_ontology.harness.runtime import gateway
    from auto_ontology.server import tenancy
    from auto_ontology.server.packs import tenantdb

    base = context_for_user(EU)
    gw = gateway()
    # Two conversations: a new message ends the user's earlier turn in the SAME conversation (ADR-14), so the
    # non-data turn gets its own conversation and does not close the data turn.
    turn = gw.open_turn(
        dataclasses.replace(base, conversation_id="smoke-data"),
        message="hoeveel rijen staan er in de tabel?",
    )
    check("data turn classified as a data question", turn.invocation.data_question)
    for origin in ("proactive", "scheduled", "tile_analysis", "background"):
        r = gw.invoke(
            machine_context(base, origin), "data.sql_read", {"sql": "select 1"}
        )
        print(f"== sql from {origin} ->", r.status, r.policy.reason)
        check(f"sql from {origin} denied", r.status == "denied")
    other = gw.open_turn(
        dataclasses.replace(base, conversation_id="smoke-other"),
        message="vat het dieselcontract samen",
    )
    r = gw.invoke(other, "data.sql_read", {"sql": "select 1"})
    print("== sql in a chat turn not about data ->", r.status, r.policy.reason)
    check(
        "sql in a non-data turn denied for that reason",
        r.status == "denied"
        and "not a question about the data" in (r.policy.reason or ""),
    )
    gw.close_turn(other)
    r = gw.invoke(
        turn,
        "data.sql_read",
        {
            "sql": "select table_schema, count(*) from information_schema.tables group by 1"
        },
    )
    print("== system catalog ->", r.status, r.policy.reason, r.error)
    check(
        "system catalog refused inside an open data turn (by the SQL guard, not the turn rule)",
        r.status in ("denied", "failed")
        and "not a question about the data" not in (r.policy.reason or "")
        and "no open chat turn" not in (r.policy.reason or ""),
    )
    t = [x for x in tenancy.all_tenants() if x.tenant_id == "demo_mena_energy_001"][0]
    tables = re.findall(
        r"\b([a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*)\b",
        tenantdb.schema_text(t.catalog_database, 5),
    )
    tbl = tables[0] if tables else None
    print("   warehouse:", t.catalog_database, "first table:", tbl)
    check("a warehouse table to count", tbl is not None)
    if tbl:
        r = gw.invoke(
            turn,
            "data.sql_read",
            {"sql": f"select count(*) as n from {tbl}", "purpose": "row count"},
        )
        print(
            "== sql_read in the user's data chat turn ->",
            r.status,
            r.error,
            r.output,
            [(e.kind, e.source, e.version) for e in r.evidence_refs],
            r.duration_ms,
            "ms",
        )
        check(
            "sql_read in the user's data chat turn completed", r.status == "completed"
        )
        # independent check of the same figure, outside the harness
        independent = tenantdb.query(
            t.catalog_database, f"select count(*) as n from {tbl}"
        )
        print("   independent count:", independent)
        n = (r.output or {}).get("rows", [{}])[0].get("n") if r.output else None
        check(
            "in-turn count equals the independent count",
            n is not None and n == independent[0]["n"],
        )
        if n is not None:
            # finance.verify on the live result: recomputed from the server's own rows; "row_count" has no
            # authoritative definition, so the honest answer is "unverified", never "verified"
            claim = {
                "claim_id": "rows",
                "measure": "row_count",
                "value": str(n),
                "unit": "count",
                "operands": [{"execution_id": r.execution_id, "row": 0, "column": "n"}],
            }
            v = gw.invoke(turn, "finance.verify", {"claims": [claim]})
            state = v.output and v.output["state"]
            print(
                "== finance.verify on the live count ->",
                v.status,
                state,
                v.output
                and {k["name"]: k["status"] for k in v.output["claims"][0]["checks"]},
            )
            check(
                "live count without a definition is not verified", state == "unverified"
            )
            wrong = dict(claim, value=str(n + 1))
            v = gw.invoke(turn, "finance.verify", {"claims": [wrong]})
            print(
                "== finance.verify, count + 1 ->",
                v.status,
                v.output and v.output["state"],
            )
            check(
                "count + 1 is rejected",
                bool(v.output) and v.output["state"] == "rejected",
            )
    r = gw.invoke(turn, "data.sql_read", {"sql": "select pg_terminate_backend(1)"})
    print("== write/admin fn ->", r.status, r.error)
    check("admin function refused", r.status in ("denied", "failed"))
    gw.close_turn(turn)
    r = gw.invoke(turn, "data.sql_read", {"sql": "select 1"})
    print("== sql after the turn closed ->", r.status, r.policy.reason)
    check("sql after the turn closed denied", r.status == "denied")
    # the real HTTP entry point: a composer turn, SQL in it, then closed
    cc = c
    plain = cc.post(
        "/chat/turns", headers=H(EU), json={"message": "how many rows per table"}
    )
    check("chat turn without the composer mark refused (403)", plain.status_code == 403)
    opened = cc.post(
        "/chat/turns",
        headers={**H(EU), "x-harness-chat-entry": "composer"},
        json={"message": "how many rows per table", "conversation_id": "smoke-http"},
    )
    check("composer chat turn opened (201)", opened.status_code == 201)
    if opened.status_code == 201:
        tid = opened.json()["turn_id"]
        r = inv(
            EU,
            {
                "capability_id": "data.sql_read",
                "input": {"sql": "select 1 as one"},
                "turn_id": tid,
            },
        )
        print(
            "== sql over HTTP in a composer turn ->", r["status"], r["policy"]["reason"]
        )
        check("sql over HTTP in a composer turn completed", r["status"] == "completed")
        cc.delete(f"/chat/turns/{tid}", headers=H(EU))
        r = inv(
            EU,
            {
                "capability_id": "data.sql_read",
                "input": {"sql": "select 1 as one"},
                "turn_id": tid,
            },
        )
        check("sql over HTTP after DELETE denied", r["status"] == "denied")
    r = inv(
        EU,
        {
            "capability_id": "ontology.search",
            "input": {"query": "ebitda", "database": "mena_ecl"},
        },
    )
    print("== body database ->", r["status"], r["error"])
    for who, u in (("energy", EU), ("bank", BU)):
        r = inv(
            u,
            {
                "capability_id": "ontology.search",
                "input": {"query": "EBITDA margin", "k": 3},
            },
        )
        print(
            f"== ontology.search {who} ->",
            r["status"],
            r.get("error"),
            [
                (h["database_name"], h["label"], h["name"])
                for h in (r["output"] or {}).get("hits", [])
            ],
            r["duration_ms"],
            "ms",
        )
    r = inv(
        EU,
        {
            "capability_id": "knowledge.search",
            "input": {
                "query": "how much did the diesel price increase in April 2026",
                "k": 3,
            },
        },
    )
    print(
        "== knowledge.search energy ->",
        r["status"],
        r.get("error"),
        r["output"] and r["output"]["abstained"],
        [
            (h["kind"], h.get("document_id"), h.get("anchor"), h["score"])
            for h in (r["output"] or {}).get("hits", [])
        ][:5],
        r["duration_ms"],
        "ms",
    )
    docs = [h for h in (r["output"] or {}).get("hits", []) if h["kind"] == "document"]
    check(
        "energy document search finds the diesel supply agreement",
        any(h.get("document_id") == "SA-2025-114" for h in docs),
    )
    if docs:
        ch = docs[0]["chunk_id"]
        e = js(c.get(f"/knowledge/evidence/{ch}", headers=H(EU)))
        o = e["output"] or {}
        print(
            "== evidence energy ->",
            e["status"],
            o.get("document_id"),
            o.get("anchor"),
            o.get("version"),
            o.get("effective_date"),
            (o.get("excerpt") or "")[:80].replace("\n", " "),
        )
        e = js(c.get(f"/knowledge/evidence/{ch}", headers=H(BU)))
        print("== evidence bank user ->", e["status"], e["error"])
        check("bank user cannot open an energy excerpt", e["status"] == "denied")
    r = inv(
        BU,
        {
            "capability_id": "knowledge.search",
            "input": {
                "query": "diesel price escalation April 2026",
                "include_ontology": False,
            },
        },
    )
    print(
        "== knowledge.search bank on energy topic ->",
        r["status"],
        r["output"]["abstained"],
        r["output"]["reason"][:90],
        [h.get("document_id") for h in r["output"]["hits"]],
    )
    check(
        "bank search on an energy topic finds no energy document",
        not any(
            h.get("document_id") in {d["document_id"] for d in docs}
            for h in r["output"]["hits"]
        ),
    )
    # the main chat's document answer (spec P2b): quoted passages, as the signed-in user, Dutch question
    from auto_ontology.server.chat import documents as chat_documents

    answer = chat_documents.document_answer(
        EU, "wat zegt het dieselcontract over prijsverhoging", "smoke-docs"
    )
    raw = inv(
        EU,
        {
            "capability_id": "knowledge.search",
            "input": {
                "query": "wat zegt het dieselcontract over prijsverhoging",
                "k": 5,
                "include_ontology": False,
            },
        },
    )
    print(
        "   search for it ->",
        raw["status"],
        raw.get("error"),
        raw["output"] and (raw["output"]["abstained"], raw["output"]["reason"][:120]),
        [
            (h.get("document_id"), h["score"])
            for h in (raw["output"] or {}).get("hits", [])
        ][:5],
    )
    print(
        "== chat document answer energy ->", (answer or "")[:160].replace("\n", " | ")
    )
    check(
        "chat document answer quotes the diesel supply agreement",
        bool(answer)
        and answer.startswith("Uit de documenten")
        and "diesel" in answer.lower(),
    )
    check(
        "chat sends a data question to the agent, not to documents",
        chat_documents.document_answer(
            EU, "how many invoices per month in 2026", "smoke-docs"
        )
        is None,
    )
    with psycopg.connect(dsn()) as cn:
        print(
            "== ledger",
            cn.execute(
                "select json_agg(x) from (select capability_id, invocation_origin, status, count(*) n from harness_rag_smoke.capability_call group by 1,2,3 order by 1,2,3) x"
            ).fetchone()[0],
        )
        print(
            "== verification records",
            cn.execute(
                "select json_agg(x) from (select state, summary from harness_rag_smoke.verification order by created_at) x"
            ).fetchone()[0],
        )
        print(
            "   payload in ledger?",
            cn.execute(
                "select coalesce(bool_or(evidence_refs::text ilike '%%select%%' or evidence_refs::text ilike '%%percent%%' or policy_reason ilike '%%select %%'), false) from harness_rag_smoke.capability_call"
            ).fetchone()[0],
        )
finally:
    for attempt in range(
        20
    ):  # the shared server may be at its connection limit for a moment
        try:
            with psycopg.connect(dsn(), autocommit=True) as cn:
                cn.execute("DROP SCHEMA IF EXISTS harness_rag_smoke CASCADE")
            print("smoke schema dropped")
            break
        except psycopg.OperationalError as exc:
            print(
                "   cleanup waiting for a connection:", str(exc).splitlines()[-1][:80]
            )
            time.sleep(3)
    else:
        print("SMOKE SCHEMA NOT DROPPED: drop harness_rag_smoke by hand")
        FAILED.append("cleanup")
    print("server errors logged:", len(SERVER_ERRORS))
    for line in sorted(set(SERVER_ERRORS))[:8]:
        print("   server error:", line)
    print(f"checks failed: {len(FAILED)}", *FAILED, sep="\n  ")
    if FAILED:
        sys.exit(1)
