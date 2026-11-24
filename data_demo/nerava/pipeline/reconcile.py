"""Run the reconciliation SQL (sql/recon/R*.sql). A violation query passes when it returns no rows."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import duckdb

from .. import settings

RECON_DIR = settings.PKG_DIR / "sql" / "recon"
METRIC_DIR = settings.PKG_DIR / "sql" / "metrics"
REPORT_ONLY = {"R16_eliminations"}


def sql_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def run_sql(con: duckdb.DuckDBPyConnection, sql: str, params: dict[str, Any]) -> tuple[list[str], list[tuple[Any, ...]]]:
    used = set(re.findall(r"\$([a-z_]+)", sql))
    missing = used - set(params)
    if missing:
        raise ValueError(f"missing SQL parameters: {sorted(missing)}")
    cur = con.execute(sql.rstrip().rstrip(";"), {k: v for k, v in params.items() if k in used})
    cols = [d[0] for d in cur.description]
    return cols, cur.fetchall()


def reconcile(con: duckdb.DuckDBPyConnection, period: str, scope: str | None = None, sample: int = 5) -> list[dict[str, Any]]:
    out = []
    for f in sorted(RECON_DIR.glob("R*.sql")):
        sql = sql_text(f)
        cols, rows = run_sql(con, sql, {"period": period})
        rep = f.stem in REPORT_ONLY
        out.append({"id": f.stem.split("_")[0], "name": f.stem, "file": f"sql/recon/{f.name}", "kind": "report" if rep else "violations",
                    "status": "report" if rep else ("pass" if not rows else "fail"), "violations": 0 if rep else len(rows),
                    "columns": cols, "sample": [list(map(_j, r)) for r in rows[:sample]]})
    return out


def _j(v: Any) -> Any:
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    return str(v)


def segment_summary(con: duckdb.DuckDBPyConnection, period: str, segment: str | None) -> list[dict[str, Any]]:
    sql = """SELECT e.segment, g.entity_id, round(-sum(g.amount_usd), 2) AS ebitda_usd, count(*) AS gl_lines
             FROM canon.fact_gl_line g JOIN canon.dim_entity e USING (entity_id)
             WHERE g.in_ebitda AND g.period_id = ? AND (? IS NULL OR e.segment = ?) GROUP BY ALL ORDER BY 1, 2"""
    rows = con.execute(sql, [period, segment, segment]).fetchall()
    return [{"segment": r[0], "entity_id": r[1], "ebitda_usd": float(r[2]), "gl_lines": r[3]} for r in rows]
