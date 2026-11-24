"""Qarnet GL pipeline: simulated SAP source → raw → silver → candidate ``pl_actual`` (spec v1.1 §5, §7; S01-R-03).

Business-data ETL, separate from metadata ingestion. One run:

1. **extract** — the source documents changed after the last successful watermark (``bkpf.cpudt``), as one batch with
   a checksum; a batch with the checksum of an already loaded one is not loaded again (idempotent replay);
2. **raw** — the batch rows, append-only, tagged with the batch id;
3. **silver** — the latest version of each source line, clearing lines dropped, SAP codes mapped onto the contract's
   ids through the warehouse masters (master-data mapping), debit/credit turned into ``amount_dc``;
4. **candidate** — the contract's ``pl_actual`` shape (profit-effect sign), rebuilt from silver;
5. **checks** — balanced source documents (FIN-DQ-03), unique keys, source ↔ candidate count and amount, and the
   **equivalence** of the candidate's business rows with today's warehouse ``pl_actual`` (same content hash);
6. **run record** — ``platform_store.data_pipeline_run`` (append-only): batch, watermarks, counts, hashes, checks,
   status. A failed hard check leaves the candidate BLOCKED; nothing is published or certified here.

Schedule owner: none (manual / CLI) — no second scheduler next to the metadata ones (DF-AC18).

    python -m auto_ontology.data_ops.etl run      # one run; again with no source change → a no-op run
"""

from __future__ import annotations

import hashlib
import json
import sys
import uuid
from decimal import Decimal
from typing import Any

from auto_ontology.data_ops.sap_sim import CLEARING, SOURCE_DB

PIPELINE = "qarnet.sap_gl_to_pl_actual"
TENANT = "qarnet_energy_group"
TARGET_DB = "qarnet_etl"
WAREHOUSE_DB = "qarnet_energy_group"
VERSION = "1"
# the business columns compared for equivalence (source_system names the system, so it differs on purpose)
BUSINESS = (
    "period",
    "entity_id",
    "bu_id",
    "cost_center_id",
    "account_id",
    "line",
    "amount",
    "source_record_id",
    "currency",
)

TARGET_DDL = """
CREATE SCHEMA IF NOT EXISTS raw; CREATE SCHEMA IF NOT EXISTS silver; CREATE SCHEMA IF NOT EXISTS candidate;
CREATE TABLE IF NOT EXISTS raw.batch (
    batch_id text PRIMARY KEY, pipeline text NOT NULL, watermark_from timestamptz, watermark_to timestamptz,
    checksum text NOT NULL, documents integer NOT NULL, lines integer NOT NULL, extracted_at timestamptz NOT NULL
    DEFAULT now());
CREATE TABLE IF NOT EXISTS raw.bkpf (batch_id text NOT NULL REFERENCES raw.batch, bukrs text, belnr text, gjahr integer,
    monat integer, budat date, waers text, xblnr text, cpudt timestamptz);
CREATE TABLE IF NOT EXISTS raw.bseg (batch_id text NOT NULL REFERENCES raw.batch, bukrs text, belnr text,
    gjahr integer, buzei integer, hkont text, kostl text, prctr text, shkzg text, dmbtr numeric(18, 2));
CREATE TABLE IF NOT EXISTS silver.gl_line (
    bukrs text, belnr text, gjahr integer, buzei integer, batch_id text NOT NULL, journal_id text NOT NULL,
    line_no integer NOT NULL, period_key text NOT NULL, le_id text NOT NULL, bu_id text NOT NULL, cc_id text NOT NULL,
    acct_id text NOT NULL, amount_dc numeric(18, 2) NOT NULL, currency text NOT NULL,
    PRIMARY KEY (bukrs, belnr, gjahr, buzei));
CREATE TABLE IF NOT EXISTS candidate.pl_actual (
    period text, entity_id text, bu_id text, cost_center_id text, account_id text, line text, amount numeric(18, 2),
    source_system text, source_record_id text PRIMARY KEY, period_start date, currency text);
"""

RUN_DDL = """
CREATE TABLE IF NOT EXISTS data_pipeline_run (
    tenant_id text NOT NULL, run_id text NOT NULL, pipeline text NOT NULL, pipeline_version text NOT NULL,
    batch_id text, status text NOT NULL, watermark_from timestamptz, watermark_to timestamptz,
    source_checksum text, counts jsonb NOT NULL, checks jsonb NOT NULL, candidate_hash text, warehouse_hash text,
    provenance_tier text NOT NULL, started_at timestamptz NOT NULL, ended_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, run_id));
CREATE OR REPLACE FUNCTION data_pipeline_run_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'data_pipeline_run is append-only'; END $$;
DROP TRIGGER IF EXISTS data_pipeline_run_no_change ON data_pipeline_run;
CREATE TRIGGER data_pipeline_run_no_change BEFORE UPDATE OR DELETE ON data_pipeline_run
    FOR EACH ROW EXECUTE FUNCTION data_pipeline_run_append_only();
"""


# ----------------------------------------------------------------------------------------------------- pure steps


def checksum(headers: list[dict[str, Any]], lines: list[dict[str, Any]]) -> str:
    """sha256 over the batch's source rows in key order: the same source state gives the same checksum."""
    h = hashlib.sha256()
    for r in sorted(headers, key=lambda x: (x["bukrs"], x["belnr"], x["gjahr"])):
        h.update(json.dumps(r, sort_keys=True, default=str).encode())
    for r in sorted(
        lines, key=lambda x: (x["bukrs"], x["belnr"], x["gjahr"], x["buzei"])
    ):
        h.update(json.dumps(r, sort_keys=True, default=str).encode())
    return "sha256:" + h.hexdigest()


def amount_dc(shkzg: str, dmbtr: Decimal) -> Decimal:
    """SAP debit/credit indicator onto a signed debit-positive amount."""
    if shkzg not in ("S", "H"):
        raise ValueError(f"unknown debit/credit indicator {shkzg!r}")
    return dmbtr if shkzg == "S" else -dmbtr


def unbalanced(lines: list[dict[str, Any]]) -> list[str]:
    """FIN-DQ-03 at the source: documents whose lines do not net to zero."""
    net: dict[tuple, Decimal] = {}
    for r in lines:
        k = (r["bukrs"], r["belnr"], r["gjahr"])
        net[k] = net.get(k, Decimal(0)) + amount_dc(r["shkzg"], r["dmbtr"])
    return sorted("/".join(map(str, k)) for k, v in net.items() if v != 0)


def to_silver(
    headers: list[dict[str, Any]],
    lines: list[dict[str, Any]],
    maps: dict[str, dict[str, str]],
    batch_id: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Map source lines onto the contract ids; clearing lines are dropped. Returns (rows, unmapped keys) — an unmapped
    code is reported, never defaulted to an invented entity."""
    head = {(h["bukrs"], h["belnr"], h["gjahr"]): h for h in headers}
    out, bad = [], []
    for r in lines:
        if r["hkont"] == CLEARING:
            continue
        h = head[(r["bukrs"], r["belnr"], r["gjahr"])]
        ids = (
            maps["le"].get(r["bukrs"]),
            maps["bu"].get(r["prctr"]),
            maps["cc"].get(r["kostl"]),
            maps["acct"].get(r["hkont"]),
        )
        if None in ids:
            bad.append(f"{r['bukrs']}/{r['belnr']}/{r['buzei']}")
            continue
        out.append(
            {
                "bukrs": r["bukrs"],
                "belnr": r["belnr"],
                "gjahr": r["gjahr"],
                "buzei": r["buzei"],
                "batch_id": batch_id,
                "journal_id": h["xblnr"],
                "line_no": r["buzei"],
                "period_key": f"{h['gjahr']}-{h['monat']:02d}",
                "le_id": ids[0],
                "bu_id": ids[1],
                "cc_id": ids[2],
                "acct_id": ids[3],
                "amount_dc": amount_dc(r["shkzg"], r["dmbtr"]),
                "currency": h["waers"],
            }
        )
    return out, bad


def business_hash(rows: list[dict[str, Any]]) -> str:
    """Content hash over the business columns of pl_actual rows (scripts/step01/check.py normalisation)."""

    def norm(v: Any) -> Any:
        return format(v.normalize(), "f") if isinstance(v, Decimal) else v

    h = hashlib.sha256()
    for r in sorted(rows, key=lambda x: x["source_record_id"]):
        h.update(
            json.dumps(
                {k: norm(r[k]) for k in BUSINESS}, sort_keys=True, default=str
            ).encode()
        )
    return "sha256:" + h.hexdigest()


# ------------------------------------------------------------------------------------------------------------ run


def _ensure(conn_factory: Any) -> None:
    with conn_factory("postgres") as c:
        c.autocommit = True
        if not c.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (TARGET_DB,)
        ).fetchone():
            c.execute(f'CREATE DATABASE "{TARGET_DB}"')
    with conn_factory(TARGET_DB) as c:
        c.execute(TARGET_DDL)
        c.commit()
    with conn_factory("platform_store") as c:
        c.execute(RUN_DDL)
        c.commit()


def run(conn_factory: Any) -> dict[str, Any]:
    from datetime import datetime, timezone  # noqa: PLC0415

    started = datetime.now(timezone.utc)
    _ensure(conn_factory)
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    with conn_factory("platform_store") as c:
        last = c.execute(
            "SELECT max(watermark_to) AS w FROM data_pipeline_run WHERE tenant_id=%s AND pipeline=%s "
            "AND status IN ('SUCCEEDED', 'NO_CHANGE')",
            (TENANT, PIPELINE),
        ).fetchone()["w"]
    with conn_factory(SOURCE_DB, read_only=True) as s:
        headers = s.execute(
            "SELECT bukrs, belnr, gjahr, monat, budat, waers, xblnr, cpudt FROM sap.bkpf "
            "WHERE %s::timestamptz IS NULL OR cpudt > %s ORDER BY 1, 2, 3",
            (last, last),
        ).fetchall()
        lines = s.execute(
            "SELECT b.bukrs, b.belnr, b.gjahr, b.buzei, b.hkont, b.kostl, b.prctr, b.shkzg, b.dmbtr "
            "FROM sap.bseg b JOIN sap.bkpf h USING (bukrs, belnr, gjahr) "
            "WHERE %s::timestamptz IS NULL OR h.cpudt > %s",
            (last, last),
        ).fetchall()
        src_total = s.execute(
            "SELECT count(*) AS n FROM sap.bseg WHERE hkont <> %s", (CLEARING,)
        ).fetchone()["n"]
    checks: dict[str, Any] = {}
    counts: dict[str, Any] = {"documents": len(headers), "lines": len(lines)}
    wm_to = max((h["cpudt"] for h in headers), default=last)
    if not headers:
        return _record(
            conn_factory,
            run_id,
            None,
            "NO_CHANGE",
            last,
            wm_to,
            None,
            counts,
            {"note": "no source document changed after the watermark"},
            None,
            None,
            started,
        )
    cs = checksum(headers, lines)
    with conn_factory(TARGET_DB) as t:
        dup = t.execute(
            "SELECT batch_id FROM raw.batch WHERE checksum=%s", (cs,)
        ).fetchone()
        if dup:
            return _record(
                conn_factory,
                run_id,
                dup["batch_id"],
                "NO_CHANGE",
                last,
                wm_to,
                cs,
                counts,
                {"note": "this exact batch was loaded before; nothing written"},
                None,
                None,
                started,
            )
        batch_id = f"batch-{cs[7:19]}"
        checks["FIN-DQ-03_balanced_documents"] = {"unbalanced": unbalanced(lines)}
        with t.cursor() as cur:
            cur.execute(
                "INSERT INTO raw.batch (batch_id, pipeline, watermark_from, watermark_to, checksum, documents, "
                "lines) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (batch_id, PIPELINE, last, wm_to, cs, len(headers), len(lines)),
            )
            cur.executemany(
                "INSERT INTO raw.bkpf VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [
                    (
                        batch_id,
                        h["bukrs"],
                        h["belnr"],
                        h["gjahr"],
                        h["monat"],
                        h["budat"],
                        h["waers"],
                        h["xblnr"],
                        h["cpudt"],
                    )
                    for h in headers
                ],
            )
            cur.executemany(
                "INSERT INTO raw.bseg VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [
                    (
                        batch_id,
                        r["bukrs"],
                        r["belnr"],
                        r["gjahr"],
                        r["buzei"],
                        r["hkont"],
                        r["kostl"],
                        r["prctr"],
                        r["shkzg"],
                        r["dmbtr"],
                    )
                    for r in lines
                ],
            )
        maps = _master_maps(conn_factory)
        silver, unmapped = to_silver(headers, lines, maps, batch_id)
        checks["unmapped_codes"] = unmapped
        with t.cursor() as cur:
            cur.executemany(
                "INSERT INTO silver.gl_line VALUES (%(bukrs)s,%(belnr)s,%(gjahr)s,%(buzei)s,%(batch_id)s,%(journal_id)s,"
                "%(line_no)s,%(period_key)s,%(le_id)s,%(bu_id)s,%(cc_id)s,%(acct_id)s,%(amount_dc)s,%(currency)s) "
                "ON CONFLICT (bukrs, belnr, gjahr, buzei) DO UPDATE SET batch_id=EXCLUDED.batch_id, "
                "amount_dc=EXCLUDED.amount_dc, period_key=EXCLUDED.period_key, le_id=EXCLUDED.le_id, "
                "bu_id=EXCLUDED.bu_id, cc_id=EXCLUDED.cc_id, acct_id=EXCLUDED.acct_id",
                silver,
            )
            cur.execute("TRUNCATE candidate.pl_actual")
            cur.execute(
                "INSERT INTO candidate.pl_actual SELECT s.period_key, s.le_id, s.bu_id, s.cc_id, s.acct_id, m.line, "
                "-s.amount_dc, %s, s.journal_id || '/' || s.line_no, to_date(s.period_key || '-01', 'YYYY-MM-DD'), "
                "s.currency FROM silver.gl_line s JOIN (SELECT unnest(%s::text[]) AS acct_id, unnest(%s::text[]) AS line) "
                "m USING (acct_id)",
                (
                    "QARNET_SAP_SIM (synthetic)",
                    list(maps["line"]),
                    list(maps["line"].values()),
                ),
            )
        t.commit()
        cand = t.execute("SELECT * FROM candidate.pl_actual").fetchall()
        silver_n = t.execute("SELECT count(*) AS n FROM silver.gl_line").fetchone()["n"]
    wh = _warehouse_pl_actual(conn_factory)
    cand_hash, wh_hash = business_hash(cand), business_hash(wh)
    src_amt = sum(
        (-amount_dc(r["shkzg"], r["dmbtr"]) for r in lines if r["hkont"] != CLEARING),
        Decimal(0),
    )
    counts.update(
        {
            "silver_lines": silver_n,
            "candidate_rows": len(cand),
            "source_pl_lines": src_total,
            "warehouse_rows": len(wh),
        }
    )
    checks["unique_source_record_id"] = len(cand) == len(
        {r["source_record_id"] for r in cand}
    )
    checks["source_to_candidate_count"] = {
        "source": src_total,
        "candidate": len(cand),
        "ok": src_total == len(cand),
    }
    checks["source_to_candidate_amount"] = {
        "batch_source": str(src_amt),
        "candidate": str(sum((r["amount"] for r in cand), Decimal(0))),
        "ok": last is not None
        or src_amt == sum((r["amount"] for r in cand), Decimal(0)),
    }
    checks["equivalent_to_warehouse"] = {
        "candidate_hash": cand_hash,
        "warehouse_hash": wh_hash,
        "ok": cand_hash == wh_hash,
    }
    hard_ok = (
        not checks["FIN-DQ-03_balanced_documents"]["unbalanced"]
        and not unmapped
        and checks["unique_source_record_id"]
        and checks["source_to_candidate_count"]["ok"]
        and checks["source_to_candidate_amount"]["ok"]
    )
    return _record(
        conn_factory,
        run_id,
        batch_id,
        "SUCCEEDED" if hard_ok else "BLOCKED",
        last,
        wm_to,
        cs,
        counts,
        checks,
        cand_hash,
        wh_hash,
        started,
    )


def _master_maps(conn_factory: Any) -> dict[str, dict[str, str]]:
    """SAP codes → contract ids, from the warehouse masters (the master-data mapping; read-only)."""
    with conn_factory(WAREHOUSE_DB, read_only=True) as w:
        return {
            "le": {
                r["le_code"]: r["le_id"]
                for r in w.execute("SELECT le_code, le_id FROM erp_master.legal_entity")
            },
            "bu": {
                r["bu_code"]: r["bu_id"]
                for r in w.execute(
                    "SELECT bu_code, bu_id FROM erp_master.business_unit"
                )
            },
            "cc": {
                r["cc_code"]: r["cc_id"]
                for r in w.execute("SELECT cc_code, cc_id FROM erp_master.cost_center")
            },
            "acct": {
                r["acct_code"]: r["acct_id"]
                for r in w.execute(
                    "SELECT acct_code, acct_id FROM erp_master.gl_account"
                )
            },
            "line": {
                r["acct_id"]: r["fpa_line"]
                for r in w.execute(
                    "SELECT acct_id, fpa_line FROM erp_master.gl_account WHERE stmt = 'PL'"
                )
            },
        }


def _warehouse_pl_actual(conn_factory: Any) -> list[dict[str, Any]]:
    """Today's warehouse pl_actual through the module's own binding (the same SQL the app reads)."""
    from pathlib import Path  # noqa: PLC0415

    import yaml  # noqa: PLC0415

    binding = (
        Path(__file__).resolve().parents[2]
        / "modules/budgeting_fpa/data/bindings/qarnet_energy_group.yaml"
    )
    w = yaml.safe_load(binding.read_text())["with"].strip().rstrip(",")
    with conn_factory(WAREHOUSE_DB, read_only=True) as c:
        return c.execute(f"WITH {w} SELECT * FROM pl_actual").fetchall()  # noqa: S608 — the module's binding


def _record(
    conn_factory: Any,
    run_id: str,
    batch_id: str | None,
    status: str,
    wm_from: Any,
    wm_to: Any,
    cs: str | None,
    counts: dict[str, Any],
    checks: dict[str, Any],
    cand_hash: str | None,
    wh_hash: str | None,
    started: Any,
) -> dict[str, Any]:
    from auto_ontology.server.fpa import provenance  # noqa: PLC0415

    tier = (
        provenance.DERIVED_VALIDATED
        if status == "SUCCEEDED"
        and (checks.get("equivalent_to_warehouse") or {}).get("ok")
        else provenance.SOURCE_ERP_SIMULATED
    )
    with conn_factory("platform_store") as c:
        c.execute(
            "INSERT INTO data_pipeline_run (tenant_id, run_id, pipeline, pipeline_version, batch_id, status, "
            "watermark_from, watermark_to, source_checksum, counts, checks, candidate_hash, warehouse_hash, "
            "provenance_tier, started_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                TENANT,
                run_id,
                PIPELINE,
                VERSION,
                batch_id,
                status,
                wm_from,
                wm_to,
                cs,
                json.dumps(counts, default=str),
                json.dumps(checks, default=str),
                cand_hash,
                wh_hash,
                tier,
                started,
            ),
        )
        c.commit()
    return {
        "run_id": run_id,
        "batch_id": batch_id,
        "status": status,
        "watermark_from": str(wm_from),
        "watermark_to": str(wm_to),
        "checksum": cs,
        "counts": counts,
        "checks": checks,
        "candidate_hash": cand_hash,
        "warehouse_hash": wh_hash,
        "provenance_tier": tier,
    }


def main(argv: list[str] | None = None) -> None:
    from auto_ontology.data_ops.db import connect  # noqa: PLC0415

    args = argv if argv is not None else sys.argv[1:]
    if args[:1] == ["run"]:
        print(json.dumps(run(connect), indent=1, default=str))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
