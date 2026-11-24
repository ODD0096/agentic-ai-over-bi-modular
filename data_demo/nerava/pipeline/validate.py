"""Data-quality rules, reconciliations and fixture checks -> a machine-readable report (and dq.exception).

Baseline definition: after ``pipeline`` (seed base -> ingest -> publish incremental -> ingest -> canonical),
every rule passes with zero exceptions. Known *business* exceptions (open JV disputes, the October IC item in
transit, the unallocated-account line) are reported separately as data, not as DQ failures.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import duckdb
import yaml

from .. import settings
from ..analytics import fixtures as FX
from ..util import write_json
from .canonical import SHORT, connect
from .extract import clock, list_batches, verify_batches
from .reconcile import reconcile


def _ts(s: str) -> datetime:
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


class Rules:
    def __init__(self, p: settings.Params, con: duckdb.DuckDBPyConnection):
        self.p, self.con = p, con
        self.rules: list[dict[str, Any]] = []
        self.exc: list[dict[str, Any]] = []

    def rule(self, rid: str, severity: str, desc: str, rows: list[dict[str, Any]], code: str | None = None, status: str | None = None) -> None:
        st = status or ("pass" if not rows else "fail")
        self.rules.append({"rule_id": rid, "severity": severity, "description": desc, "status": st, "exceptions": len(rows)})
        for r in rows:
            self.exc.append({"code": code or rid, "rule_id": rid, "severity": severity, **{k: (str(v) if not isinstance(v, (int, float, str, type(None))) else v)
                                                                                          for k, v in r.items()}})

    def q(self, sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
        return self.con.execute(sql, params or []).fetchall()

    # ------------------------------------------------------------------ contract checks (raw)
    def contracts(self) -> None:
        for sid, short in SHORT.items():
            con_ = settings.contract(sid)
            for t, spec in con_["tables"].items():
                name = f"raw.{short}_{t}"
                cols = {r[0] for r in self.q(f"DESCRIBE {name}")}
                rows = []
                for c in spec.get("not_null", []):
                    if c in cols:
                        n = self.q(f"SELECT count(*) FROM {name} WHERE {c} IS NULL OR CAST({c} AS VARCHAR) = ''")[0][0]
                        if n:
                            rows.append({"source_id": sid, "table": t, "column": c, "rows": n})
                self.rule(f"CON-NN-{sid}-{t}", "error", f"{sid}.{t}: not-null columns {spec.get('not_null')}", rows, "DQ-CON-NOTNULL")
                rows = []
                for c, allowed in (spec.get("allowed_values") or {}).items():
                    if c in cols:
                        vals = ", ".join(f"'{v}'" for v in allowed)
                        n = self.q(f"SELECT count(*) FROM {name} WHERE {c} IS NOT NULL AND CAST({c} AS VARCHAR) NOT IN ({vals})")[0][0]
                        if n:
                            rows.append({"source_id": sid, "table": t, "column": c, "rows": n})
                if spec.get("allowed_values"):
                    self.rule(f"CON-AV-{sid}-{t}", "error", f"{sid}.{t}: allowed values", rows, "DQ-CON-ALLOWED")
                rows = []
                for m, ms in (spec.get("measures") or {}).items():
                    ref = ms.get("currency_column") or ms.get("unit_column")
                    if m in cols and ref and ref in cols:
                        n = self.q(f"SELECT count(*) FROM {name} WHERE {m} IS NOT NULL AND ({ref} IS NULL OR CAST({ref} AS VARCHAR) = '')")[0][0]
                        if n:
                            rows.append({"source_id": sid, "table": t, "measure": m, "missing": ref, "rows": n})
                if spec.get("measures"):
                    self.rule(f"CON-CU-{sid}-{t}", "error", f"{sid}.{t}: every measure has its currency/unit", rows, "DQ-CON-CCY-UNIT")
                pk = ", ".join(spec["primary_key"])
                n = self.q(f"SELECT count(*) FROM (SELECT {pk} FROM {name} GROUP BY ALL HAVING count(*) > 1)")[0][0]
                self.rule(f"CON-PK-{sid}-{t}", "error", f"{sid}.{t}: primary key unique after dedup", [{"duplicates": n}] if n else [], "DQ-CON-PK")

    # ------------------------------------------------------------------ mapping / quarantine
    def mapping(self) -> None:
        rows = self.q("SELECT source_id, source_table, source_key, reason FROM dq.quarantine ORDER BY 1, 2, 3")
        by: dict[str, list[dict[str, Any]]] = {}
        for sid, t, k, reason in rows:
            kind = reason.split(" ")[1].upper().replace("COMPANY", "ENTITY").replace("COST", "COST_CENTRE").replace("PROFIT", "PROFIT_CENTRE")
            by.setdefault(kind, []).append({"source_id": sid, "table": t, "key": k, "reason": reason})
        for kind in ("ENTITY", "ACCOUNT", "COST_CENTRE", "PROFIT_CENTRE", "PARTNER", "VENDOR", "CUSTOMER", "WBS", "MATERIAL", "UNIT"):
            self.rule(f"MAP-{kind}", "error", f"every native {kind.lower()} code maps to a master ID (else quarantined)", by.get(kind, []),
                      f"DQ-MAP-{kind}")
        for col, tbl, label in [("entity_id", "fact_sale", "COMM seller"), ("customer_id", "fact_sale", "COMM counterparty"),
                                ("asset_id", "fact_production_daily", "historian field tag"), ("well_id", "fact_well_production_daily", "well tag"),
                                ("entity_id", "fact_po_line", "PROC purchasing org"), ("supplier_id", "fact_po_line", "PROC supplier"),
                                ("jv_id", "fact_jv_jib", "JV code"), ("entity_id", "fact_jv_jib", "JV partner code"),
                                ("cost_centre_id", "fact_payroll", "HR cost centre"), ("afe_id", "dim_afe", "AFE number"),
                                ("entity_id", "fact_plan", "plan company code"), ("account_id", "fact_plan", "plan account"),
                                ("product_id", "fact_inventory_daily", "COMM product"), ("asset_id", "fact_inventory_daily", "stock location")]:
            n = self.q(f"SELECT count(*) FROM canon.{tbl} WHERE {col} IS NULL")[0][0]
            self.rule(f"MAP-{tbl}-{col}", "error", f"{tbl}.{col}: {label} maps to a master ID", [{"table": tbl, "rows": n}] if n else [], "DQ-MAP-OTHER")

    # ------------------------------------------------------------------ freshness / availability
    def freshness(self) -> None:
        clk = _ts(clock(self.p))
        for sid, cfg in settings.sources().items():
            bs = list_batches(self.p, sid)
            good = [b for b in bs if b["status"] == "committed"]
            if bs and bs[-1]["status"] == "source_unavailable":
                self.rule(f"AVAIL-{sid}", "warning", f"{sid} available at the last extraction", [{"source_id": sid, "batch_id": bs[-1]["batch_id"]}],
                          "DQ-SRC-DOWN")
            else:
                self.rule(f"AVAIL-{sid}", "warning", f"{sid} available at the last extraction", [], "DQ-SRC-DOWN")
            if not good:
                self.rule(f"FRESH-{sid}", "error", f"{sid} has data", [{"source_id": sid}], f"DQ-FRESH-{sid}")
                continue
            fulls = [b["seq"] for b in good if b["mode"] == "full"]
            active = [b for b in good if b["seq"] >= (max(fulls) if fulls else 1)]  # the batches the canonical layer reads
            hw = max(b["high_water_mark"] for b in active if b.get("high_water_mark"))
            age = (clk - _ts(hw)).total_seconds() / 3600
            rows = [{"source_id": sid, "high_water_mark": hw, "age_hours": round(age, 1), "sla_hours": cfg["freshness_sla_hours"]}] \
                if age > cfg["freshness_sla_hours"] else []
            self.rule(f"FRESH-{sid}", "error", f"{sid} data newer than its freshness SLA ({cfg['freshness_sla_hours']} h)", rows, f"DQ-FRESH-{sid}")

    # ------------------------------------------------------------------ business-rule DQ
    def business(self) -> None:
        rows = self.q("""WITH l AS (SELECT entity_id, doc_no, line_no, posting_date, txn_ccy FROM canon.fact_gl_line WHERE txn_ccy <> 'USD'),
                              f AS (SELECT ccy, rate_date FROM canon.fact_fx_rate WHERE rate_type = 'M')
                         SELECT l.entity_id, l.doc_no, l.line_no, l.posting_date, l.txn_ccy FROM l ASOF LEFT JOIN f ON f.ccy = l.txn_ccy AND l.posting_date >= f.rate_date
                         WHERE f.rate_date IS NULL OR l.posting_date - f.rate_date > 3 ORDER BY 1, 2, 3""")
        self.rule("FX-AVAILABLE", "error", "a market FX rate exists for every non-USD GL line (same day or up to 3 days before)",
                  [{"entity_id": r[0], "doc_no": r[1], "line_no": r[2], "posting_date": r[3], "ccy": r[4]} for r in rows], "DQ-FX-MISSING")
        rows = self.q("""SELECT supplier_id, vendor_invoice_ref, amount, ccy, string_agg(invoice_id, ',' ORDER BY invoice_id) AS docs
                         FROM canon.fact_vendor_invoice GROUP BY 1, 2, 3, 4 HAVING count(*) > 1""")
        self.rule("PROC-DUP-INVOICE", "error", "no vendor invoice entered twice (same supplier, vendor reference, amount, currency)",
                  [{"supplier_id": r[0], "vendor_ref": r[1], "amount": float(r[2]), "ccy": r[3], "documents": r[4]} for r in rows], "DQ-PROC-DUP-INVOICE")
        rows = self.q("""SELECT DISTINCT g.entity_id, g.doc_no, g.fiscal_year, g.period_id, g.entered_at, p.closed_at FROM canon.fact_gl_line g
                         JOIN canon.dim_fiscal_period p USING (period_id)
                         WHERE p.status = 'closed' AND g.entered_at > CAST(p.closed_at AS TIMESTAMP)""")
        self.rule("ERP-OUT-OF-PERIOD", "error", "no document entered into a closed period after its close",
                  [{"entity_id": r[0], "doc_no": r[1], "period_id": r[3], "entered_at": r[4], "closed_at": r[5]} for r in rows], "DQ-ERP-OUT-OF-PERIOD")
        max_age = settings.sources()["SRC-MKT"]["deck_max_age_days"]
        rows = self.q("""SELECT deck_id, version, as_of FROM canon.dim_price_deck WHERE is_current AND status IN ('approved', 'superseded')
                         AND CAST(? AS DATE) - as_of > ? AND deck_id LIKE 'PD%'""", [self.p.as_of.isoformat(), max_age])
        self.rule("MKT-STALE-DECK", "error", f"current planning decks are at most {max_age} days old",
                  [{"deck_id": r[0], "version": r[1], "as_of": r[2]} for r in rows], "DQ-MKT-STALE-DECK")
        last_closed = self.q("SELECT max(period_id) FROM canon.dim_fiscal_period WHERE status = 'closed'")[0][0]
        hr = self.q("SELECT max(period_id) FROM canon.fact_payroll WHERE kind = 'actual'")[0][0]
        self.rule("HR-STALE", "error", "the HR extract covers the last closed period",
                  [{"latest_hr_period": hr, "last_closed_period": last_closed}] if (hr or "") < (last_closed or "") else [], "DQ-HR-STALE")
        rows = self.q("""WITH m AS (SELECT meter_id, well_id, reading_date, cum_oil_bbl - lag(cum_oil_bbl) OVER (PARTITION BY meter_id ORDER BY reading_date) AS delta
                                    FROM canon.fact_meter_reading)
                         SELECT m.meter_id, m.reading_date, m.delta, w.oil_bbl FROM m JOIN canon.fact_well_production_daily w
                         ON w.well_id = m.well_id AND w.prod_date = m.reading_date WHERE m.delta IS NOT NULL AND m.delta <> w.oil_bbl ORDER BY 1, 2""")
        self.rule("PROD-METER", "error", "daily meter delta equals the well's allocated oil",
                  [{"meter": r[0], "date": r[1], "delta": r[2], "well_oil": r[3]} for r in rows], "DQ-PROD-METER")
        bad = verify_batches(self.p)
        self.rule("RAW-IMMUTABLE", "error", "every raw batch file still matches its manifest checksum", bad, "DQ-RAW-CHECKSUM")
        n = self.q("SELECT count(*) FROM canon.fact_document WHERE NOT coalesce(checksum_ok, false)")[0][0]
        self.rule("DOC-CHECKSUM", "error", "every document file matches its metadata sha256", [{"rows": n}] if n else [], "DQ-DOC-CHECKSUM")


def known_business_exceptions(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    out = []
    for r in con.execute("SELECT dispute_id, jv_id, kind, amount_usd, status FROM canon.fact_jv_dispute WHERE status = 'open'").fetchall():
        out.append({"kind": "JV dispute (open)", "ref": r[0], "jv": r[1], "type": r[2], "amount_usd": float(r[3])})
    for r in con.execute("""SELECT recon_id, kind, difference_usd, status, explanation FROM canon.fact_close_reconciliation
                            WHERE kind <> 'TB_VS_GL' ORDER BY period_id DESC, recon_id LIMIT 20""").fetchall():
        out.append({"kind": "close reconciliation item", "ref": r[0], "type": r[1], "amount_usd": float(r[2]), "status": r[3], "explanation": r[4]})
    return out


def validate(p: settings.Params, report: str | Path | None = None, period: str = "2026-10", fixtures: bool = True) -> dict[str, Any]:
    con = connect(p, read_only=False)
    try:
        R = Rules(p, con)
        R.contracts()
        R.mapping()
        R.freshness()
        R.business()
        rec = reconcile(con, period)
        for r in rec:
            if r["kind"] == "violations":
                R.rule(f"REC-{r['id']}", "error", r["name"], [{"sample": r["sample"], "violations": r["violations"]}] if r["violations"] else [],
                       f"DQ-REC-{r['id']}")
        fx = FX.evaluate(con) if fixtures else []
        for f in fx:
            for a in f["assertions"]:
                R.rule(f"FIX-{f['fixture_id']}-{a['assertion']}", "error", f"fixture assertion {a['assertion']}",
                       [] if a["status"] == "pass" else [{"detail": a["detail"]}], "DQ-FIXTURE")
        con.execute("DROP TABLE IF EXISTS dq.exception")
        if R.exc:
            import pyarrow as pa  # noqa: PLC0415
            tab = pa.Table.from_pylist([{"code": e["code"], "rule_id": e["rule_id"], "severity": e["severity"],  # noqa: F841
                                         "detail": json.dumps({k: v for k, v in e.items() if k not in ("code", "rule_id", "severity")}, default=str),
                                         "resolution_state": "open"} for e in R.exc])
            con.execute("CREATE TABLE dq.exception AS SELECT * FROM tab")
        else:
            con.execute("CREATE TABLE dq.exception (code VARCHAR, rule_id VARCHAR, severity VARCHAR, detail VARCHAR, resolution_state VARCHAR)")
        biz = known_business_exceptions(con)
        con.execute("CHECKPOINT")
    finally:
        con.close()
    errors = sum(1 for e in R.exc if e["severity"] == "error")
    warns = sum(1 for e in R.exc if e["severity"] == "warning")
    counts: dict[str, int] = {}
    for e in R.exc:
        counts[e["code"]] = counts.get(e["code"], 0) + 1
    out = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "params": p.key(), "clock": clock(p),
           "summary": {"rules": len(R.rules), "passed": sum(1 for r in R.rules if r["status"] == "pass"),
                       "failed": sum(1 for r in R.rules if r["status"] == "fail"), "not_run": sum(1 for r in R.rules if r["status"] == "not_run"),
                       "errors": errors, "warnings": warns, "exception_counts": counts, "baseline_clean": errors == 0 and warns == 0},
           "rules": R.rules, "exceptions": R.exc[:500], "reconciliations": rec, "fixtures": fx, "known_business_exceptions": biz}
    if report:
        write_json(Path(report), out)
    return out


def injection_expectations() -> dict[str, Any]:
    return yaml.safe_load((settings.CONFIG_DIR / "dq_injections.yaml").read_text())["cases"]


__all__ = ["validate", "timedelta"]
