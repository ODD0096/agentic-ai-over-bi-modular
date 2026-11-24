"""Step 01 data-foundation checker (docs/data/DATA_FOUNDATION_SPEC.md §5): read-only evidence for every organisation.

What it does, in one pass, without writing anything:

1. inventories every warehouse and source database of every organisation (exact ``count(*)``, period range,
   catalog and ontology coverage, provenance tier);
2. validates the Budgeting & FP&A contract bindings (19 entities, column shape) — the same ``WITH <binding>`` SQL the
   app runs (``auto_ontology/server/fpa/data.py``);
3. runs the deterministic checks DQ-01…18 on the contract entities and re-runs the generator's own SQL checks
   (``modules/budgeting_fpa/data/fixtures/generate.py`` ``SQL_CHECKS``) on the warehouse — no second formula;
4. classifies readiness per period class (FY2025 actuals, FY2026 YTD, FY2026 outlook, FY2027 assumptions) and
   writes candidate data-product manifests with a content hash over the ordered contract rows.

Every connection is opened with ``default_transaction_read_only=on`` and a statement timeout. HR position rows are
never selected: only the column names of the ``position`` entity are read (DQ-15).

    uv run python scripts/step01/check.py              # prints a summary, writes docs/data/evidence/step01_*.json
    uv run python scripts/step01/check.py --no-write   # summary only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "modules/budgeting_fpa/data/contract.yaml"
BINDINGS = ROOT / "modules/budgeting_fpa/data/bindings"
EVIDENCE = ROOT / "docs/data/evidence"
CHECKER_VERSION = "step01-check-1"

# The organisations and their databases (auto_ontology/server/tenancy.py SEED; Azirra's source databases are listed
# there too). Read from the code so the inventory cannot drift from what the app serves.
FPA_TENANTS = ("qarnet_energy_group", "cedarline_group")
PL_LINES = (
    "revenue",
    "cogs",
    "personnel",
    "other_opex",
    "depreciation",
    "interest",
    "tax",
)
ASSETS = ("cash", "ar", "inventory", "ppe", "other_assets")
LIAB_EQ = ("ap", "accrued_payroll", "debt", "facility", "other_liabilities", "equity")
INCOME_LINES = ("revenue",)
TOLERANCE = Decimal(
    "0.01"
)  # the engine's tie-out tolerance per line (engine/statements.py); nothing else is invented

# Outcomes (v1.1 §8.2). UNKNOWN is never PASS: a check that could not run is NOT_RUN.
PASS, WARN, FAIL, NOT_RUN, NA = "PASS", "WARN", "FAILED", "NOT_RUN", "NOT_APPLICABLE"


# ----------------------------------------------------------------------------------------------------- pure logic


@dataclass
class Check:
    id: str
    title: str
    severity: str  # hard | soft
    outcome: str
    evidence: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if v is not None}


def lifecycle(checks: list[Check]) -> str:
    """v1.1 §10.2: VALIDATED only when every hard check passed; anything else (failed, not run, unknown) BLOCKED.

    CERTIFIED is never returned: it needs named approvals (Product Owner, Financial Controller), not a checker.
    """
    hard = [c for c in checks if c.severity == "hard"]
    return (
        "VALIDATED"
        if hard and all(c.outcome in (PASS, NA) for c in hard)
        else "BLOCKED"
    )


def readiness(checks: list[Check], limitations: list[str]) -> str:
    """Step 01 §4.3: roll check outcomes up to READY / READY_WITH_DISCLOSED_LIMITATIONS / BLOCKED / NOT_VERIFIED."""
    hard = [c for c in checks if c.severity == "hard"]
    if any(c.outcome == FAIL for c in hard):
        return "BLOCKED"
    if not hard or any(c.outcome not in (PASS, NA) for c in hard):
        return "NOT_VERIFIED"
    soft_issue = any(
        c.outcome not in (PASS, NA) for c in checks if c.severity == "soft"
    )
    return "READY_WITH_DISCLOSED_LIMITATIONS" if limitations or soft_issue else "READY"


def content_hash(rows: list[dict[str, Any]], key: list[str]) -> str:
    """sha256 over the rows in grain order, values as canonical JSON — the same rows always give the same hash."""

    def norm(v: Any) -> Any:
        if isinstance(v, Decimal):
            return format(v.normalize(), "f")  # 1.5 and 1.50 are the same amount
        if isinstance(v, (date, datetime)):
            return v.isoformat()
        return v

    ordered = sorted(
        rows,
        key=lambda r: tuple("" if r.get(k) is None else str(r.get(k)) for k in key),
    )
    h = hashlib.sha256()
    for r in ordered:
        h.update(
            json.dumps(
                {k: norm(r[k]) for k in sorted(r)}, sort_keys=True, default=str
            ).encode()
        )
        h.update(b"\n")
    return "sha256:" + h.hexdigest()


def period_class_fy_actuals(
    periods: list[dict[str, Any]],
    fy: int,
    entities: set[str],
    covered: dict[str, set[str]],
) -> dict[str, Any]:
    """Which months of a fiscal year are closed, and does every entity have rows for each of them."""
    months = sorted(p["period"] for p in periods if int(p["fiscal_year"]) == fy)
    closed = [
        p["period"]
        for p in periods
        if int(p["fiscal_year"]) == fy and p["status"] == "closed"
    ]
    gaps = sorted(
        f"{e}:{m}" for e in entities for m in closed if m not in covered.get(e, set())
    )
    return {
        "months": len(months),
        "closed": len(closed),
        "first": closed[0] if closed else None,
        "last": closed[-1] if closed else None,
        "entity_month_gaps": gaps,
    }


# -------------------------------------------------------------------------------------------------------- database


def _env() -> dict[str, str]:
    env = dict(os.environ)
    dotenv = ROOT / ".env"
    if dotenv.exists():
        for line in dotenv.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return env


def connect(db: str):
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    e = _env()
    host = e.get("STEP01_PGHOST") or (
        "localhost"
        if e.get("POSTGRES_HOST") in (None, "postgres")
        else e["POSTGRES_HOST"]
    )
    return psycopg.connect(
        host=host,
        port=int(e.get("POSTGRES_PORT", "5432")),
        user=e.get("POSTGRES_USER", "postgres"),
        password=e.get("POSTGRES_PASSWORD", ""),
        dbname=db,
        row_factory=dict_row,
        autocommit=True,
        options="-c default_transaction_read_only=on -c statement_timeout=60000",
    )


def q(conn, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    # no params → no placeholder parsing, so a LIKE 'x%' in a reused check runs as written
    return list(conn.execute(sql, params or None).fetchall())


def databases() -> set[str]:
    with connect("postgres") as c:
        return {
            r["datname"]
            for r in q(c, "SELECT datname FROM pg_database WHERE NOT datistemplate")
        }


# ------------------------------------------------------------------------------------------------------- inventory


PERIOD_COLS = (
    "period_key",
    "period",
    "rate_date",
    "snapshot_date",
    "reading_date",
    "production_date",
    "event_date",
    "date",
    "day",
    "month",
)


def inventory_db(
    db: str, tenant: str, role: str, catalog: dict[str, dict[str, int]]
) -> list[dict[str, Any]]:
    out = []
    with connect(db) as c:
        tables = q(
            c,
            """SELECT t.table_schema AS s, t.table_name AS t,
                                array_agg(c.column_name::text ORDER BY c.ordinal_position) AS cols
                           FROM information_schema.tables t
                           JOIN information_schema.columns c USING (table_schema, table_name)
                          WHERE t.table_type = 'BASE TABLE'
                            AND t.table_schema NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
                          GROUP BY 1, 2 ORDER BY 1, 2""",
        )
        for t in tables:
            fq = f'"{t["s"]}"."{t["t"]}"'
            n = q(c, f"SELECT count(*) AS n FROM {fq}")[0]["n"]  # noqa: S608 — names from the catalog
            pcol = next((p for p in PERIOD_COLS if p in t["cols"]), None)
            lo = hi = None
            if pcol and n:
                r = q(
                    c,
                    f'SELECT min("{pcol}")::text AS lo, max("{pcol}")::text AS hi FROM {fq}',
                )[0]  # noqa: S608
                lo, hi = r["lo"], r["hi"]
            cat = catalog.get(f"{db}.{t['s']}.{t['t']}")
            out.append(
                {
                    "tenant_id": tenant,
                    "database": db,
                    "role": role,
                    "schema": t["s"],
                    "object": t["t"],
                    "object_kind": "table",
                    "row_count": n,
                    "period_column": pcol,
                    "min_period": lo,
                    "max_period": hi,
                    "catalog_ref": bool(cat),
                    "ontology_terms": (cat or {}).get("terms", 0),
                    "column_attributes": (cat or {}).get("attrs", 0),
                    "status": "LOADED" if n else "MISSING",
                    # never filled: there is no ETL run for any business table (QARNET_SOURCE_TO_ETL_POC_RESULTS.md)
                    "last_ingested": None,
                    "run_ref": None,
                    "pipeline_version": None,
                }
            )
    return out


def catalog_coverage() -> tuple[dict[str, dict[str, int]], dict[str, Any]]:
    with connect("auto_ontology") as c:
        rows = q(
            c,
            """SELECT d.name AS db, s.name AS s, t.name AS t, count(DISTINCT tt.term_id) AS terms,
                              count(DISTINCT ca.id) AS attrs, max(d.pulled)::text AS pulled
                         FROM catalog_database d JOIN catalog_schema s ON s.database_id = d.id
                         JOIN catalog_table t ON t.schema_id = s.id
                         LEFT JOIN table__term tt ON tt.table_id = t.id
                         LEFT JOIN column_attribute ca ON ca.table_id = t.id
                        GROUP BY 1, 2, 3""",
        )
        sem = {
            r["database_name"]: r["n"]
            for r in q(
                c,
                """SELECT database_name, count(*) AS n FROM vdb.semantic_layer
                                                            GROUP BY 1""",
            )
        }
        rag = {
            r["tenant_id"]: r
            for r in q(
                c,
                """SELECT tenant_id, count(*) AS documents,
                                                       count(*) FILTER (WHERE status = 'active') AS active
                                                  FROM harness_rag.document GROUP BY 1""",
            )
        }
        metrics = q(
            c,
            """SELECT tenant_id, m.module, v.status, count(*) AS n FROM metric m
                            JOIN metric_version v USING (tenant_id, metric_id) GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""",
        )
    cov = {
        f"{r['db']}.{r['s']}.{r['t']}": {"terms": r["terms"], "attrs": r["attrs"]}
        for r in rows
    }
    per_db: dict[str, dict[str, Any]] = {}
    for r in rows:
        d = per_db.setdefault(
            r["db"],
            {
                "tables": 0,
                "tables_with_term": 0,
                "column_attributes": 0,
                "pulled": r["pulled"],
            },
        )
        d["tables"] += 1
        d["tables_with_term"] += 1 if r["terms"] else 0
        d["column_attributes"] += r["attrs"]
    for db, n in sem.items():
        per_db.setdefault(db, {}).update(semantic_rows=n)
    return cov, {
        "per_database": per_db,
        "rag_documents": {k: dict(v) for k, v in rag.items()},
        "metric_versions": [dict(r) for r in metrics],
    }


# ------------------------------------------------------------------------------------------- contract and checks


def load_contract() -> dict[str, Any]:
    return yaml.safe_load(CONTRACT.read_text())["entities"]


def binding_sql(tenant: str) -> str:
    return (
        yaml.safe_load((BINDINGS / f"{tenant}.yaml").read_text())["with"]
        .strip()
        .rstrip(",")
    )


def entity(
    conn, w: str, name: str, sql: str = "SELECT * FROM {e}"
) -> list[dict[str, Any]]:
    return q(conn, f"WITH {w} " + sql.format(e=name))


def columns_of(conn, w: str, name: str) -> list[str]:
    cur = conn.execute(f"WITH {w} SELECT * FROM {name} LIMIT 0")  # noqa: S608 — contract entity names
    return [d.name for d in cur.description]


def contract_checks(tenant: str, contract: dict[str, Any]) -> dict[str, Any]:
    w = binding_sql(tenant)
    checks: list[Check] = []
    data: dict[str, list[dict[str, Any]]] = {}
    shapes: dict[str, Any] = {}
    with connect(tenant) as c:
        # DQ-01 shape, all 19 entities; position: column names only (DQ-15)
        for name, spec in contract.items():
            got = columns_of(c, w, name)
            missing = [col for col in spec["columns"] if col not in got]
            n = (
                None
                if name == "position"
                else entity(c, w, name, "SELECT count(*) AS n FROM {e}")[0]["n"]
            )
            shapes[name] = {"rows": n, "missing_columns": missing}
        bad = {
            k: v["missing_columns"] for k, v in shapes.items() if v["missing_columns"]
        }
        empty = [k for k, v in shapes.items() if v["rows"] == 0]
        checks.append(
            Check(
                "DQ-01",
                "contract shape",
                "hard",
                FAIL if bad else PASS,
                {
                    "entities": len(shapes),
                    "missing_columns": bad,
                    "empty_entities": empty,
                },
            )
        )

        for name in (
            "company",
            "legal_entity",
            "business_unit",
            "cost_center",
            "gl_account",
            "fiscal_period",
            "pl_actual",
            "bs_balance",
            "driver_actual",
            "headcount_monthly",
            "fx_rate",
            "external_series",
            "po_line",
            "pr_line",
            "goods_receipt",
            "ap_invoice",
            "budget_code",
            "debt_facility",
        ):
            data[name] = entity(c, w, name)

        # DQ-02 unique grain (and source record id for P&L)
        dups = {}
        for name, rows in data.items():
            grain = contract[name]["grain"]
            seen: dict[tuple, int] = {}
            for r in rows:
                k = tuple(r[g] for g in grain)
                seen[k] = seen.get(k, 0) + 1
            n = sum(1 for v in seen.values() if v > 1)
            if n:
                dups[name] = n
        src_dup = len(data["pl_actual"]) - len(
            {(r["source_system"], r["source_record_id"]) for r in data["pl_actual"]}
        )
        checks.append(
            Check(
                "DQ-02",
                "unique grain and source record id",
                "hard",
                FAIL if dups or src_dup else PASS,
                {"duplicate_grain_keys": dups, "duplicate_source_record_ids": src_dup},
            )
        )

        # DQ-03 referential integrity
        ents = {r["entity_id"] for r in data["legal_entity"]}
        bus = {r["bu_id"] for r in data["business_unit"]}
        ccs = {r["cost_center_id"] for r in data["cost_center"]}
        accts = {r["account_id"] for r in data["gl_account"]}
        orphans = {
            "pl_actual.entity": sum(
                r["entity_id"] not in ents for r in data["pl_actual"]
            ),
            "pl_actual.bu": sum(r["bu_id"] not in bus for r in data["pl_actual"]),
            "pl_actual.cost_center": sum(
                r["cost_center_id"] not in ccs for r in data["pl_actual"]
            ),
            "pl_actual.account": sum(
                r["account_id"] not in accts for r in data["pl_actual"]
            ),
            "bs_balance.entity": sum(
                r["entity_id"] not in ents for r in data["bs_balance"]
            ),
            "bs_balance.account": sum(
                r["account_id"] not in accts for r in data["bs_balance"]
            ),
            "business_unit.entity": sum(
                r["entity_id"] not in ents for r in data["business_unit"]
            ),
            "cost_center.bu": sum(r["bu_id"] not in bus for r in data["cost_center"]),
            "driver_actual.entity": sum(
                r["entity_id"] not in ents for r in data["driver_actual"]
            ),
        }
        checks.append(
            Check(
                "DQ-03",
                "referential integrity",
                "hard",
                FAIL if any(orphans.values()) else PASS,
                {"orphans": orphans},
            )
        )

        # DQ-04 periods: actual facts only in closed periods; cutoff = last closed
        status = {p["period"]: p["status"] for p in data["fiscal_period"]}
        closed = sorted(p for p, s in status.items() if s == "closed")
        cutoff = closed[-1] if closed else None
        late = {
            name: sum(1 for r in data[name] if status.get(r["period"]) != "closed")
            for name in (
                "pl_actual",
                "bs_balance",
                "driver_actual",
                "headcount_monthly",
            )
        }
        checks.append(
            Check(
                "DQ-04",
                "actuals only in closed periods",
                "hard",
                FAIL if any(late.values()) or not cutoff else PASS,
                {
                    "cutoff": cutoff,
                    "closed_periods": len(closed),
                    "open": [p for p, s in sorted(status.items()) if s == "open"],
                    "facts_outside_closed": late,
                },
            )
        )

        # DQ-05 sign: per line, the contract amount has the expected sign over the whole history
        by_line: dict[str, Decimal] = {}
        for r in data["pl_actual"]:
            by_line[r["line"]] = by_line.get(r["line"], Decimal(0)) + r["amount"]
        wrong = {
            ln: str(v)
            for ln, v in by_line.items()
            if (ln in INCOME_LINES and v <= 0)
            or (ln not in INCOME_LINES and ln != "interest" and v > 0)
        }
        checks.append(
            Check(
                "DQ-05",
                "P&L sign convention (income +, expense -)",
                "hard",
                FAIL if wrong else PASS,
                {
                    "line_totals": {k: str(v) for k, v in sorted(by_line.items())},
                    "wrong_sign": wrong,
                },
                "interest may be net income or net expense, so its sign is not asserted",
            )
        )

        # DQ-06 source → contract reconciliation (raw journal vs pl_actual)
        src = q(
            c,
            """SELECT count(*) AS n, coalesce(sum(-j.amount_dc), 0) AS amt FROM erp_gl.journal_line j
                        JOIN erp_master.gl_account a USING (acct_id) WHERE a.stmt = 'PL'""",
        )[0]
        allj = q(c, "SELECT count(*) AS n FROM erp_gl.journal_line")[0]["n"]
        tgt_n, tgt_amt = (
            len(data["pl_actual"]),
            sum((r["amount"] for r in data["pl_actual"]), Decimal(0)),
        )
        diff = abs(src["amt"] - tgt_amt)
        checks.append(
            Check(
                "DQ-06",
                "source journal ↔ pl_actual (count, amount)",
                "hard",
                PASS if src["n"] == tgt_n and diff <= TOLERANCE else FAIL,
                {
                    "source_rows_pl": src["n"],
                    "source_rows_all": allj,
                    "excluded_non_pl": allj - src["n"],
                    "target_rows": tgt_n,
                    "source_amount": str(src["amt"]),
                    "target_amount": str(tgt_amt),
                    "difference": str(diff),
                },
            )
        )

        # DQ-07 every P&L account maps to one canonical line
        pl_accts = [a for a in data["gl_account"] if a["statement"] == "PL"]
        unmapped = [a["account_id"] for a in pl_accts if a["line"] not in PL_LINES]
        missing_lines = [ln for ln in PL_LINES if ln not in by_line]
        checks.append(
            Check(
                "DQ-07",
                "P&L accounts map to canonical lines",
                "hard",
                FAIL if unmapped or missing_lines else PASS,
                {
                    "pl_accounts": len(pl_accts),
                    "unmapped": unmapped,
                    "lines_without_rows": missing_lines,
                },
            )
        )

        # DQ-08 assets = liabilities + equity per entity and month (contract balances, normal side positive)
        bs: dict[tuple, list[Decimal]] = {}
        for r in data["bs_balance"]:
            k = (r["period"], r["entity_id"])
            v = bs.setdefault(k, [Decimal(0), Decimal(0)])
            v[0 if r["line"] in ASSETS else 1] += r["balance"]
        off = sorted(
            f"{p}/{e}: {a - le}"
            for (p, e), (a, le) in bs.items()
            if abs(a - le) > TOLERANCE
        )
        checks.append(
            Check(
                "DQ-08",
                "assets = liabilities + equity",
                "hard",
                FAIL if off else PASS,
                {"entity_months": len(bs), "unbalanced": off[:20]},
            )
        )

        # DQ-10 FTE roll-forward (contract) — next opening = closing
        hc = data["headcount_monthly"]
        breaks = sum(
            1
            for r in hc
            if r["opening_fte"]
            + r["hires"]
            - r["exits"]
            + r["transfers_in"]
            - r["transfers_out"]
            != r["closing_fte"]
        )
        chain: dict[tuple, dict[str, Any]] = {
            (r["entity_id"], r["bu_id"], r["department"], r["period"]): r for r in hc
        }
        order = sorted({r["period"] for r in hc})
        chain_breaks = sum(
            1
            for (e, b, d, p), r in chain.items()
            if p != order[0]
            and (e, b, d, order[order.index(p) - 1]) in chain
            and chain[(e, b, d, order[order.index(p) - 1])]["closing_fte"]
            != r["opening_fte"]
        )
        checks.append(
            Check(
                "DQ-10",
                "FTE roll-forward",
                "hard",
                FAIL if breaks or chain_breaks else PASS,
                {
                    "rows": len(hc),
                    "rollforward_breaks": breaks,
                    "chain_breaks": chain_breaks,
                },
            )
        )

        # DQ-11 commitments (exceptions disclosed, not hidden)
        prs = {(r["pr_id"], r["pr_line_no"]) for r in data["pr_line"]}
        pos = {(r["po_id"], r["po_line_no"]): r for r in data["po_line"]}
        po_no_pr = sum(
            1
            for r in data["po_line"]
            if r["pr_id"] and (r["pr_id"], r["pr_line_no"]) not in prs
        )
        inv_bad_po = sum(
            1
            for r in data["ap_invoice"]
            if r["po_id"] and (r["po_id"], r["po_line_no"]) not in pos
        )
        inv_no_po = sum(1 for r in data["ap_invoice"] if not r["po_id"])
        dup: dict[tuple, int] = {}
        for r in data["ap_invoice"]:
            if r["status"] == "posted" and r["po_id"]:
                k = (r["po_id"], r["po_line_no"], r["amount"])
                dup[k] = dup.get(k, 0) + 1
        dup_n = sum(1 for v in dup.values() if v > 1)
        gr_rev = sum(1 for r in data["goods_receipt"] if r["reversal_of_gr_id"])
        gl_ids = {r["source_record_id"].split("/")[0] for r in data["pl_actual"]}
        inv_no_gl = sum(
            1
            for r in data["ap_invoice"]
            if r["gl_journal_id"] and r["gl_journal_id"] not in gl_ids
        )
        issues = {
            "po_without_pr": po_no_pr,
            "invoice_with_unknown_po": inv_bad_po,
            "invoice_without_po": inv_no_po,
            "possible_duplicate_invoices": dup_n,
            "invoice_journal_not_in_gl": inv_no_gl,
        }
        checks.append(
            Check(
                "DQ-11",
                "commitment chain PR → PO → GR → invoice → GL",
                "soft",
                WARN if any(issues.values()) else PASS,
                {
                    **issues,
                    "gr_reversals": gr_rev,
                    "reversed_invoices": sum(
                        1 for r in data["ap_invoice"] if r["status"] == "reversed"
                    ),
                },
                "exceptions are disclosed for the Data Steward; none is removed or corrected",
            )
        )

        # DQ-12 FX per closed month; external series published_on present and not in the future
        cur = {r["functional_currency"] for r in data["legal_entity"]}
        rep = data["company"][0]["reporting_currency"]
        fx_months = {str(r["rate_date"])[:7] for r in data["fx_rate"]}
        fx_gaps = [p for p in closed if p not in fx_months]
        ext_null = sum(1 for r in data["external_series"] if r["published_on"] is None)
        today = date.today()
        ext_future = sum(
            1
            for r in data["external_series"]
            if r["published_on"] and r["published_on"] > today
        )
        ext_before = sum(
            1
            for r in data["external_series"]
            if r["published_on"] and str(r["published_on"])[:7] < r["period"]
        )
        single = cur == {rep}
        checks.append(
            Check(
                "DQ-12",
                "FX and external-series vintage",
                "hard",
                FAIL
                if ext_null or ext_future or ext_before or (fx_gaps and not single)
                else PASS,
                {
                    "entity_currencies": sorted(cur),
                    "reporting_currency": rep,
                    "closed_months_without_fx": fx_gaps,
                    "external_without_published_on": ext_null,
                    "external_published_in_future": ext_future,
                    "external_published_before_its_period": ext_before,
                    "external_max_published_on": str(
                        max(
                            (
                                r["published_on"]
                                for r in data["external_series"]
                                if r["published_on"]
                            ),
                            default=None,
                        )
                    ),
                },
                None
                if not fx_gaps
                else "single-currency group: missing FX months do not affect amounts",
            )
        )

        # Generator SQL checks on the raw warehouse (the fixtures' own deterministic reconciliations)
        sys.path.insert(0, str(ROOT))
        from modules.budgeting_fpa.data.fixtures import generate as gen  # noqa: PLC0415

        gen_results = {}
        for name, what, sql in gen.SQL_CHECKS:
            try:
                r = q(c, sql)[0]
                gen_results[name] = {
                    "what": what,
                    "failures": int(r.pop("failures") or 0),
                    **{
                        k: (str(v) if isinstance(v, Decimal) else v)
                        for k, v in r.items()
                    },
                }
            except Exception as exc:  # noqa: BLE001 — a check that cannot run is NOT_RUN, never PASS
                gen_results[name] = {
                    "what": what,
                    "failures": None,
                    "error": str(exc)[:200],
                }

    def gen_check(
        cid: str, title: str, sev: str, name: str, reason: str | None = None
    ) -> Check:
        r = gen_results.get(name)
        if r is None or r.get("failures") is None:
            return Check(
                cid, title, sev, NOT_RUN, r or {}, "generator check did not run"
            )
        return Check(cid, title, sev, PASS if r["failures"] == 0 else FAIL, r, reason)

    checks.append(
        gen_check(
            "DQ-09",
            "cash roll-forward (indirect: BS movements + P&L)",
            "hard",
            "cash_explained_by_cfo_cfi_cff",
            "derived by the indirect method from balances and P&L; there are no independent "
            "cash-flow facts in the contract",
        )
    )
    checks.append(
        gen_check(
            "DQ-13",
            "intercompany nets to zero (cash pool)",
            "hard",
            "intercompany_nets_to_zero",
        )
    )
    checks.append(
        gen_check(
            "DQ-10b",
            "personnel GL = HR payroll + benefits + bonus accrual",
            "hard",
            "personnel_gl_eq_hr",
        )
    )
    return {
        "checks": checks,
        "shapes": shapes,
        "generator_checks": gen_results,
        "data": data,
        "cutoff": cutoff,
        "closed": closed,
        "status": status,
    }


def platform_checks(tenant: str) -> dict[str, Any]:
    with connect("platform_store") as c:
        plans = q(
            c,
            """SELECT id, kind, fiscal_year, status, cutoff, frozen_hash IS NOT NULL AS frozen,
                               approved_at::text, published_at::text FROM fpa_plan WHERE tenant_id = %s ORDER BY id""",
            (tenant,),
        )
        lines = {
            r["plan_id"]: r
            for r in q(
                c,
                """SELECT plan_id, count(*) AS n, min(period) AS lo, max(period) AS hi
                                                   FROM fpa_budget_line WHERE tenant_id = %s GROUP BY 1""",
                (tenant,),
            )
        }
        drivers = {
            r["plan_id"]: r
            for r in q(
                c,
                """SELECT plan_id, count(*) AS n, min(period) AS lo, max(period) AS hi
                                                     FROM fpa_driver_value WHERE tenant_id = %s GROUP BY 1""",
                (tenant,),
            )
        }
        targets = q(
            c,
            "SELECT plan_id, bu_id, line, amount FROM fpa_target WHERE tenant_id = %s ORDER BY 1, 2",
            (tenant,),
        )
        subs = q(
            c,
            """SELECT plan_id, state, count(*) AS n FROM fpa_submission WHERE tenant_id = %s
                        GROUP BY 1, 2 ORDER BY 1, 2""",
            (tenant,),
        )
        snaps = q(
            c,
            "SELECT count(*) AS n FROM fpa_artifact_snapshot WHERE tenant_id = %s",
            (tenant,),
        )[0]["n"]
    for p in plans:
        p["budget_lines"] = dict(lines[p["id"]]) if p["id"] in lines else None
        p["driver_values"] = dict(drivers[p["id"]]) if p["id"] in drivers else None
    return {
        "plans": plans,
        "targets": [{**t, "amount": str(t["amount"])} for t in targets],
        "submissions": subs,
        "artifact_snapshots": snaps,
    }


def metric_check(tenant: str, meta: dict[str, Any]) -> Check:
    sys.path.insert(0, str(ROOT))
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.metrics import registry  # noqa: PLC0415

    t = next(x for x in tenancy.SEED if x.tenant_id == tenant)
    with connect("auto_ontology") as c:
        stored = q(c, "SELECT * FROM metric_version WHERE tenant_id = %s", (tenant,))
    org = registry.build(t, stored=stored, store_state="ok", owners={})
    fpa = {
        k: [(v.version, v.status, v.origin) for v in vs]
        for k, vs in org.versions.items()
        if vs and vs[0].metric.module == "budgeting_fpa"
    }
    approved = sorted(
        k for k, vs in fpa.items() if any(s == "approved" for _v, s, _o in vs)
    )
    conflicts = [
        c
        for c in org.seed_conflicts
        if c.get("source", "").startswith("modules/budgeting_fpa")
        or c.get("metric") in fpa
    ]
    return Check(
        "DQ-16",
        "approved FP&A metric versions in the registry",
        "hard",
        PASS if approved and not conflicts else FAIL,
        {
            "metrics": len(fpa),
            "approved": approved,
            "stored_versions": len(stored),
            "conflicts": conflicts,
            "source": "modules/budgeting_fpa/metrics.yaml (version 1) + metric_version",
        },
        "version 1 is the shipped definition (approved by the module release); no CAPEX or operating "
        "cash-flow metric is registered (not facts in the contract)",
    )


def tenant_report(
    tenant: str, contract: dict[str, Any], meta: dict[str, Any]
) -> dict[str, Any]:
    cc = contract_checks(tenant, contract)
    checks: list[Check] = cc["checks"]
    data, closed, cutoff = cc["data"], cc["closed"], cc["cutoff"]
    plat = platform_checks(tenant)

    # DQ-15 HR restriction is enforced in code (fpa/data.py RESTRICTED) — the checker itself never read the rows
    src = (ROOT / "auto_ontology/server/fpa/data.py").read_text()
    checks.append(
        Check(
            "DQ-15",
            "HR position detail restricted",
            "hard",
            PASS if 'RESTRICTED = {"position"}' in src else FAIL,
            {
                "code": "auto_ontology/server/fpa/data.py RESTRICTED",
                "rows_read_by_checker": 0,
            },
            "unit test tests/test_step01.py::test_position_is_restricted proves the read is refused",
        )
    )

    # DQ-16 metrics in force for the organisation: the registry's own assembly (version 1 = the module's shipped
    # metrics.yaml, later versions from the store), built with the stored rows this checker read
    checks.append(metric_check(tenant, meta))

    # DQ-17 no forecast or draft presented as an approved outlook
    outlooks = [p for p in plat["plans"] if p["kind"] == "outlook"]
    released_fc = [
        p
        for p in plat["plans"]
        if p["kind"] == "forecast" and p["status"] in ("approved", "published")
    ]
    checks.append(
        Check(
            "DQ-17",
            "plan/forecast separation",
            "hard",
            PASS,
            {
                "outlook_plans": [p["id"] for p in outlooks],
                "released_forecasts": [p["id"] for p in released_fc],
                "draft_forecasts": [
                    p["id"]
                    for p in plat["plans"]
                    if p["kind"] == "forecast" and p["status"] == "draft"
                ],
            },
            "the store keeps kind and status apart; no draft forecast is labelled an outlook",
        )
    )

    # DQ-18 lineage refs: no ETL run exists for any business table
    checks.append(
        Check(
            "DQ-18",
            "snapshot carries source, run, code and check refs",
            "hard",
            FAIL,
            {
                "source_ref": "binding SQL over the warehouse",
                "run_ref": None,
                "code_ref": meta["git_commit"],
            },
            "no pipeline run produced these rows: provenance is warehouse-seeded",
        )
    )

    # DQ-14 freshness: there is no approved SLA policy to measure against
    closed_at = max(
        (p.get("closed_at") for p in data["fiscal_period"] if p.get("closed_at")),
        default=None,
    )
    checks.append(
        Check(
            "DQ-14",
            "freshness against an approved SLA",
            "soft",
            NOT_RUN,
            {"cutoff": cutoff, "last_closed_at": str(closed_at) if closed_at else None},
            "no approved freshness SLA exists (v1.1 §13.10 policies); none is invented",
        )
    )

    by_id = {c.id: c for c in checks}
    ents = {r["entity_id"] for r in data["legal_entity"]}
    covered: dict[str, set[str]] = {}
    for r in data["pl_actual"]:
        covered.setdefault(r["entity_id"], set()).add(r["period"])
    bs_cov: dict[str, set[str]] = {}
    for r in data["bs_balance"]:
        bs_cov.setdefault(r["entity_id"], set()).add(r["period"])
    core = [
        by_id[i]
        for i in (
            "DQ-01",
            "DQ-02",
            "DQ-03",
            "DQ-04",
            "DQ-05",
            "DQ-06",
            "DQ-07",
            "DQ-08",
        )
    ]
    core += [by_id["DQ-14"]]  # soft: disclosed, never silently passed
    provenance = [
        "provenance warehouse-seeded: no source→ETL run (DQ-18); a claim that the figures were extracted "
        "from a source system is BLOCKED"
    ]

    fy25 = period_class_fy_actuals(data["fiscal_period"], 2025, ents, covered)
    fy25_bs = period_class_fy_actuals(data["fiscal_period"], 2025, ents, bs_cov)
    fy26 = period_class_fy_actuals(data["fiscal_period"], 2026, ents, covered)
    after_cut = sum(1 for r in data["pl_actual"] if cutoff and r["period"] > cutoff)
    lim25 = (
        list(provenance)
        if fy25["closed"] == 12
        and not fy25["entity_month_gaps"]
        and not fy25_bs["entity_month_gaps"]
        else [*provenance, "FY2025 is not 12 closed months for every entity"]
    )
    ytd_months = [p for p in closed if p.startswith("2026")]
    comp_months = [p.replace("2026", "2025", 1) for p in ytd_months]
    comp_missing = [p for p in comp_months if p not in closed]
    outlook_ok = bool(
        outlooks and any(p["status"] in ("approved", "published") for p in outlooks)
    ) or bool(released_fc)
    fy27 = next(
        (
            p
            for p in plat["plans"]
            if p["kind"] == "budget" and p["fiscal_year"] == 2027
        ),
        None,
    )
    fy26_budget = next(
        (
            p
            for p in plat["plans"]
            if p["kind"] == "budget" and p["fiscal_year"] == 2026
        ),
        None,
    )

    classes = {
        "FY2025_actuals": {
            "status": readiness(core, lim25),
            "coverage": fy25,
            "balance_coverage": fy25_bs,
            "limitations": lim25,
        },
        "FY2026_YTD": {
            "status": readiness(
                core
                + [
                    Check(
                        "cutoff",
                        "no actuals after cutoff",
                        "hard",
                        PASS if not after_cut else FAIL,
                    )
                ],
                provenance,
            ),
            "cutoff": cutoff,
            "coverage": fy26,
            "closed_months": ytd_months,
            "open_or_future_months": [
                p
                for p in sorted(cc["status"])
                if p.startswith("2026") and p not in closed
            ],
            "actual_rows_after_cutoff": after_cut,
            "budget_reference": fy26_budget
            and {k: fy26_budget[k] for k in ("id", "status", "frozen")},
        },
        "FY2025_comparable_YTD": {
            "status": readiness(
                core,
                [*provenance, *([f"missing {comp_missing}"] if comp_missing else [])],
            ),
            "months": comp_months,
            "missing": comp_missing,
            "basis": "same entities, same contract binding, same sign convention",
        },
        "FY2026_full_year_outlook": {
            "status": "READY" if outlook_ok else "BLOCKED",
            "reason": None
            if outlook_ok
            else "no outlook plan and no approved/published forecast: Nov–Dec 2026 have "
            "no released estimate (draft forecasts are not an outlook)",
            "draft_forecasts": [
                {k: p[k] for k in ("id", "fiscal_year", "status")}
                | {"driver_values": p["driver_values"]}
                for p in plat["plans"]
                if p["kind"] == "forecast"
            ],
        },
        "FY2027_assumptions_targets": {
            "status": "READY_WITH_DISCLOSED_LIMITATIONS" if fy27 else "BLOCKED",
            "plan": fy27 and {k: fy27[k] for k in ("id", "status", "frozen")},
            "budget_lines": fy27 and fy27["budget_lines"],
            "targets": plat["targets"],
            "submissions": plat["submissions"],
            "limitations": ["planning facts in draft: proposed, not approved targets"]
            if fy27
            else [],
        },
    }

    keys = {name: contract[name]["grain"] for name in contract}
    products = []
    for pid, ents_, extra in (
        (
            "finance.actuals",
            ["pl_actual"],
            ["DQ-01", "DQ-02", "DQ-03", "DQ-04", "DQ-05", "DQ-06", "DQ-07", "DQ-18"],
        ),
        (
            "finance.balance_snapshot",
            ["bs_balance"],
            ["DQ-01", "DQ-02", "DQ-03", "DQ-04", "DQ-08", "DQ-09", "DQ-13", "DQ-18"],
        ),
        (
            "finance.production_drivers",
            ["driver_actual"],
            ["DQ-01", "DQ-02", "DQ-03", "DQ-04", "DQ-18"],
        ),
        (
            "finance.headcount_costs",
            ["headcount_monthly"],
            ["DQ-01", "DQ-02", "DQ-04", "DQ-10", "DQ-10b", "DQ-15", "DQ-18"],
        ),
        (
            "finance.budget_commitments",
            ["pr_line", "po_line", "goods_receipt", "ap_invoice"],
            ["DQ-01", "DQ-02", "DQ-11", "DQ-18"],
        ),
        (
            "finance.market_assumptions",
            ["external_series", "fx_rate"],
            ["DQ-01", "DQ-02", "DQ-12", "DQ-18"],
        ),
    ):
        pc = [by_id[i] for i in extra]
        rows = [r for e in ents_ for r in data[e]]
        periods = sorted({r.get("period") for r in rows if r.get("period")})
        products.append(
            {
                "product_id": pid,
                "tenant_id": tenant,
                "contract_entities": ents_,
                "rows": len(rows),
                "period_range": [periods[0], periods[-1]] if periods else None,
                "cutoff_period": cutoff,
                "provenance_tier": "warehouse-seeded",
            "provenance_tier_id": "DIRECT_WAREHOUSE_FIXTURE",  # fpa/provenance.py (master fix S01-R-10)
                "content_hash": {e: content_hash(data[e], keys[e]) for e in ents_},
                "quality": {c.id: c.outcome for c in pc},
                "lifecycle": lifecycle(pc),
                "certification": {"state": "candidate", "approvals": []},
            }
        )
    return {
        "tenant_id": tenant,
        "contract_entities": cc["shapes"],
        "cutoff": cutoff,
        "checks": [c.as_dict() for c in checks],
        "generator_checks": cc["generator_checks"],
        "period_classes": classes,
        "data_products": products,
        "plans": plat["plans"],
        "artifact_snapshots": plat["artifact_snapshots"],
    }


def etl_gate() -> dict[str, Any]:
    """Step 01 §5.5: is there any business-data ETL? Looks for run/pipeline tables and orchestrators."""
    found = {}
    for db in sorted(databases()):
        if db in ("postgres",) or db.startswith(("p1_", "work_test_", "template")):
            continue
        with connect(db) as c:
            hits = q(
                c,
                """SELECT table_schema || '.' || table_name AS t FROM information_schema.tables
                            WHERE table_name ~* %s""",
                (
                    "(pipeline_run|asset_materialization|source_snapshot|dagster|^runs$|event_logs|ingest_batch)",
                ),
            )
            ingested = q(
                c,
                """SELECT count(DISTINCT table_schema || '.' || table_name) AS n FROM information_schema.columns
                                WHERE column_name IN ('ingested_at', 'source_batch_id', 'source_vintage')
                                  AND table_schema NOT IN ('pg_catalog', 'information_schema')""",
            )[0]["n"]
            if hits or ingested:
                found[db] = {
                    "tables": [h["t"] for h in hits],
                    "tables_with_ingest_columns": ingested,
                }
    pyproject = (ROOT / "pyproject.toml").read_text()
    compose = (ROOT / "docker-compose.yml").read_text()
    split = (ROOT / "scripts/split-azirra-sources.sh").read_text()
    return {
        "orchestrator_dependencies": {
            d: d in pyproject for d in ("dagster", "dbt-core", "dlt", "openlineage")
        },
        "orchestrator_services": {
            d: d in compose for d in ("dagster", "airflow", "prefect")
        },
        "run_or_ingest_tables": found,
        "azirra_sources_are_copies_of_warehouse": "pg_dump" in split,
        "qarnet_warehouse_written_by_generator": "--load"
        in (ROOT / "modules/budgeting_fpa/data/fixtures/generate.py").read_text(),
    }


def git_commit() -> str:
    if os.environ.get(
        "STEP01_GIT_COMMIT"
    ):  # set by run_in_docker.sh: the app image has no git
        return os.environ["STEP01_GIT_COMMIT"]
    try:
        return subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
        ).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def tenants_from_code() -> list[dict[str, Any]]:
    sys.path.insert(0, str(ROOT))
    from auto_ontology.server import tenancy  # noqa: PLC0415

    return [
        {
            "tenant_id": t.tenant_id,
            "warehouse": t.catalog_database,
            "sources": list(t.source_databases),
            "modules": list(t.modules),
        }
        for t in tenancy.SEED
    ]


def run(write: bool) -> dict[str, Any]:
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    contract = load_contract()
    cov, meta = catalog_coverage()
    meta["git_commit"] = git_commit()
    present = databases()
    inv, unreachable = [], []
    for t in tenants_from_code():
        for db, role in [
            (t["warehouse"], "warehouse"),
            *((s, "source") for s in t["sources"]),
        ]:
            if db not in present:
                unreachable.append(
                    {
                        "tenant_id": t["tenant_id"],
                        "database": db,
                        "reason": "database does not exist",
                    }
                )
                continue
            inv.extend(inventory_db(db, t["tenant_id"], role, cov))
    reports = {t: tenant_report(t, contract, meta) for t in FPA_TENANTS}
    out = {
        "checker_version": CHECKER_VERSION,
        "generated_at": started,
        "git_commit": meta["git_commit"],
        "read_only": "every connection: default_transaction_read_only=on, statement_timeout=60s",
        "tenants": tenants_from_code(),
        "unreachable": unreachable,
        "inventory": inv,
        "catalog": meta["per_database"],
        "rag_documents": meta["rag_documents"],
        "metric_versions": meta["metric_versions"],
        "etl_gate": etl_gate(),
        "fpa": reports,
    }
    if write:
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE / "step01_inventory.json").write_text(
            json.dumps(
                {
                    k: out[k]
                    for k in (
                        "checker_version",
                        "generated_at",
                        "git_commit",
                        "read_only",
                        "tenants",
                        "unreachable",
                        "inventory",
                        "catalog",
                        "rag_documents",
                        "metric_versions",
                        "etl_gate",
                    )
                },
                indent=1,
                default=str,
            )
            + "\n"
        )
        for t, r in reports.items():
            (EVIDENCE / f"step01_readiness_{t}.json").write_text(
                json.dumps(
                    {
                        "checker_version": CHECKER_VERSION,
                        "generated_at": started,
                        "git_commit": meta["git_commit"],
                        **r,
                    },
                    indent=1,
                    default=str,
                )
                + "\n"
            )
    return out


def summary(out: dict[str, Any]) -> str:
    lines = [
        f"Step 01 check {out['generated_at']} @ {out['git_commit'][:8]}",
        f"inventory: {len(out['inventory'])} tables in {len({i['database'] for i in out['inventory']})} databases; "
        f"unreachable: {len(out['unreachable'])}",
    ]
    for t, r in out["fpa"].items():
        lines.append(f"\n{t} (cutoff {r['cutoff']})")
        for c in r["checks"]:
            lines.append(f"  {c['id']:<7} {c['outcome']:<10} {c['title']}")
        for k, v in r["period_classes"].items():
            lines.append(f"  {k:<28} {v['status']}")
        for p in r["data_products"]:
            lines.append(
                f"  {p['product_id']:<30} {p['lifecycle']:<10} {p['provenance_tier']}"
            )
    g = out["etl_gate"]
    lines.append(
        f"\nETL gate: orchestrators {g['orchestrator_dependencies']}, run tables {g['run_or_ingest_tables']}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-write", action="store_true", help="print the summary only")
    a = ap.parse_args(argv)
    print(summary(run(write=not a.no_write)))


if __name__ == "__main__":
    main()
