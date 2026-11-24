"""A simulated SAP general ledger for Qarnet (SYNTHETIC; Data Integration spec v1.1 §6.4, master fix S01-R-03).

The source is built from the fixture generator's in-memory company model (``modules/budgeting_fpa/data/fixtures/
generate.py`` ``build_qarnet``) — the same facts the warehouse fixture was made from — **never copied from the
warehouse**. It is shaped like an SAP FI document ledger: ``bkpf`` (document headers) and ``bseg`` (line items, debit
``S`` / credit ``H`` with a positive amount). Every document balances: the P&L lines are offset by one line on the
clearing account ``199999`` (FIN-DQ-03 becomes checkable at the source). Field names follow SAP; the data is fictional.

    python -m auto_ontology.data_ops.sap_sim build     # (re)creates database qarnet_sap_sim
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

SOURCE_DB = "qarnet_sap_sim"
CLEARING = "199999"
SOURCE_SYSTEM = "QARNET_SAP_SIM (synthetic)"

DDL = """
CREATE SCHEMA IF NOT EXISTS sap;
COMMENT ON SCHEMA sap IS 'SYNTHETIC simulated SAP FI ledger for the fictional Qarnet Energy Group';
CREATE TABLE IF NOT EXISTS sap.t001 (bukrs text PRIMARY KEY, butxt text NOT NULL, waers text NOT NULL, land1 text);
CREATE TABLE IF NOT EXISTS sap.cepc (prctr text PRIMARY KEY, bukrs text NOT NULL REFERENCES sap.t001, ktext text);
CREATE TABLE IF NOT EXISTS sap.csks (kostl text PRIMARY KEY, prctr text NOT NULL REFERENCES sap.cepc, ktext text);
CREATE TABLE IF NOT EXISTS sap.ska1 (saknr text PRIMARY KEY, txt50 text NOT NULL, xbilk boolean NOT NULL);
CREATE TABLE IF NOT EXISTS sap.bkpf (
    bukrs text NOT NULL REFERENCES sap.t001, belnr text NOT NULL, gjahr integer NOT NULL, monat integer NOT NULL,
    budat date NOT NULL, bldat date NOT NULL, blart text NOT NULL, waers text NOT NULL, xblnr text NOT NULL,
    cpudt timestamptz NOT NULL, usnam text NOT NULL, PRIMARY KEY (bukrs, belnr, gjahr));
CREATE TABLE IF NOT EXISTS sap.bseg (
    bukrs text NOT NULL, belnr text NOT NULL, gjahr integer NOT NULL, buzei integer NOT NULL, hkont text NOT NULL
    REFERENCES sap.ska1, kostl text REFERENCES sap.csks, prctr text REFERENCES sap.cepc, shkzg text NOT NULL
    CHECK (shkzg IN ('S', 'H')), dmbtr numeric(18, 2) NOT NULL CHECK (dmbtr >= 0),
    PRIMARY KEY (bukrs, belnr, gjahr, buzei), FOREIGN KEY (bukrs, belnr, gjahr) REFERENCES sap.bkpf);
"""


def _company() -> Any:
    root = Path(__file__).resolve().parents[2]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from modules.budgeting_fpa.data.fixtures import generate as gen  # noqa: PLC0415

    return gen.build_qarnet()


def documents(company: Any) -> dict[str, list[tuple]]:
    """The source rows (pure): masters, one balanced document per generator journal, in a stable order."""
    t = company.tables
    les = t["erp_master.legal_entity"].dicts()
    bus = t["erp_master.business_unit"].dicts()
    ccs = t["erp_master.cost_center"].dicts()
    accts = t["erp_master.gl_account"].dicts()
    le_code = {x["le_id"]: x["le_code"] for x in les}
    bu_code = {x["bu_id"]: x["bu_code"] for x in bus}
    cc_code = {x["cc_id"]: x["cc_code"] for x in ccs}
    acct_code = {x["acct_id"]: x["acct_code"] for x in accts}
    out: dict[str, list[tuple]] = {
        "t001": [
            (x["le_code"], x["le_name"], x["func_currency"], x.get("country"))
            for x in les
        ],
        "cepc": [(x["bu_code"], le_code[x["le_id"]], x["bu_name"]) for x in bus],
        "csks": [(x["cc_code"], bu_code[x["bu_id"]], x["cc_name"]) for x in ccs],
        "ska1": [(x["acct_code"], x["acct_name"], x["stmt"] == "BS") for x in accts]
        + [(CLEARING, "GL clearing (sim)", True)],
        "bkpf": [],
        "bseg": [],
    }
    by_doc: dict[str, list[tuple]] = {}
    for r in t["erp_gl.journal_line"].rows:
        by_doc.setdefault(r[0], []).append(r)
    for n, (jid, lines) in enumerate(sorted(by_doc.items()), start=1):
        _j, _l, period, posting, le, *_rest = lines[0]
        bukrs = le_code[le]
        belnr = f"{1900000000 + n:010d}"
        gjahr, monat = int(period[:4]), int(period[5:7])
        # entered two days after month end, at 17:00 UTC (the source's change timestamp; the ETL watermark)
        cpudt = datetime(
            posting.year, posting.month, posting.day, 17, tzinfo=timezone.utc
        ) + timedelta(days=2)
        out["bkpf"].append(
            (
                bukrs,
                belnr,
                gjahr,
                monat,
                posting,
                posting,
                "SA",
                lines[0][9],
                jid,
                cpudt,
                "SIM_BATCH",
            )
        )
        net = Decimal(0)
        for r in sorted(lines, key=lambda x: x[1]):
            _jid, line_no, _p, _d, _le, bu, cc, acct, amt, *_x = r
            net += amt
            out["bseg"].append(
                (
                    bukrs,
                    belnr,
                    gjahr,
                    line_no,
                    acct_code[acct],
                    cc_code[cc],
                    bu_code[bu],
                    "S" if amt >= 0 else "H",
                    abs(amt),
                )
            )
        if net:
            out["bseg"].append(
                (
                    bukrs,
                    belnr,
                    gjahr,
                    900,
                    CLEARING,
                    None,
                    None,
                    "H" if net > 0 else "S",
                    abs(net),
                )
            )
    return out


def build(conn_factory: Any) -> dict[str, int]:
    """(Re)create the source database's contents. Only this synthetic database is written."""
    rows = documents(_company())
    with conn_factory("postgres") as c:
        c.autocommit = True
        if not c.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (SOURCE_DB,)
        ).fetchone():
            c.execute(f'CREATE DATABASE "{SOURCE_DB}"')
    with conn_factory(SOURCE_DB) as c:
        c.execute(DDL)
        c.execute("TRUNCATE sap.bseg, sap.bkpf, sap.csks, sap.cepc, sap.t001, sap.ska1")
        for table in ("t001", "cepc", "csks", "ska1", "bkpf", "bseg"):
            if rows[table]:
                n = len(rows[table][0])
                with c.cursor() as cur:
                    cur.executemany(
                        f"INSERT INTO sap.{table} VALUES ({', '.join(['%s'] * n)})",
                        rows[table],
                    )  # noqa: S608
        c.commit()
    return {k: len(v) for k, v in rows.items()}


def main(argv: list[str] | None = None) -> None:
    from auto_ontology.data_ops.db import connect  # noqa: PLC0415

    args = argv if argv is not None else sys.argv[1:]
    if args[:1] == ["build"]:
        print(build(connect))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
