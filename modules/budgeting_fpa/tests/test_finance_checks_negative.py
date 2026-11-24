"""Negative tests of the deterministic finance checks (master fix S01-R-08): each reconciliation in the generator's
``SQL_CHECKS`` must FAIL on a deliberately broken copy of the Qarnet warehouse, not only pass on the clean one.

A throw-away database ``negchk_<hex>`` gets the generator's tables (without foreign keys, so a defect can be planted),
one defect is planted per case, the named check must report failures > 0, and the database is dropped. Skipped without
PostgreSQL. Never touches the demo warehouses.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest

from modules.budgeting_fpa.data.fixtures import generate as gen

pytestmark = pytest.mark.skipif(not os.environ.get("POSTGRES_PASSWORD"), reason="needs PostgreSQL")

CHECKS = {name: sql for name, _what, sql in gen.SQL_CHECKS}


def _base() -> str:
    return (f"postgresql://{os.environ.get('POSTGRES_USER', 'postgres')}:{os.environ['POSTGRES_PASSWORD']}@"
            f"{os.environ.get('POSTGRES_HOST', 'localhost')}:{os.environ.get('POSTGRES_PORT', '5432')}")


@pytest.fixture()
def warehouse() -> Iterator[object]:
    import psycopg  # noqa: PLC0415
    from psycopg import sql  # noqa: PLC0415

    db = f"negchk_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(_base() + "/postgres", autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
    company = gen.build_qarnet()
    conn = psycopg.connect(f"{_base()}/{db}")
    try:
        for name, tb in company.tables.items():
            schema, table = name.split(".")
            conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
            cols = sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(n), sql.SQL(t)) for n, t in tb.columns)
            conn.execute(sql.SQL("CREATE TABLE {}.{} ({})").format(sql.Identifier(schema), sql.Identifier(table), cols))
            with conn.cursor().copy(sql.SQL("COPY {}.{} FROM STDIN").format(sql.Identifier(schema),
                                                                           sql.Identifier(table))) as cp:
                for row in tb.rows:
                    cp.write_row(row)
        conn.commit()
        yield conn
    finally:
        conn.close()
        with psycopg.connect(_base() + "/postgres", autocommit=True) as c:
            c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(db)))


def failures(conn: object, name: str) -> int:
    row = conn.execute(CHECKS[name]).fetchone()  # type: ignore[attr-defined]
    cols = [d.name for d in conn.execute(CHECKS[name]).description]  # type: ignore[attr-defined]
    return int(dict(zip(cols, row, strict=True))["failures"] or 0)


def test_clean_copy_passes_the_checks_used_below(warehouse: object) -> None:
    for name in ("bs_balanced", "bs_assets_eq_liabilities_equity", "cash_explained_by_cfo_cfi_cff",
                 "intercompany_nets_to_zero", "personnel_gl_eq_hr", "headcount_rollforward", "periods_and_cutoff"):
        assert failures(warehouse, name) == 0, name


def test_unbalanced_balance_sheet_fails(warehouse: object) -> None:
    warehouse.execute("UPDATE erp_gl.balance_snapshot SET closing_dc = closing_dc + 100 WHERE snapshot_id = "  # type: ignore[attr-defined]
                      "(SELECT min(snapshot_id) FROM erp_gl.balance_snapshot)")
    assert failures(warehouse, "bs_balanced") > 0
    assert failures(warehouse, "bs_assets_eq_liabilities_equity") > 0


def test_cash_pool_imbalance_fails_cash_and_intercompany(warehouse: object) -> None:
    # move 50 from cash into the cash-pool receivable: the balance sheet still balances, the pool does not net out
    warehouse.execute("""UPDATE erp_gl.balance_snapshot b SET closing_dc = closing_dc + 50 FROM erp_master.gl_account a
                          WHERE a.acct_id = b.acct_id AND a.acct_name LIKE 'Intercompany cash pool receivable%'
                            AND b.period_key = '2026-03' AND b.le_id = 'oe-cor'""")  # type: ignore[attr-defined]
    warehouse.execute("""UPDATE erp_gl.balance_snapshot b SET closing_dc = closing_dc - 50 FROM erp_master.gl_account a
                          WHERE a.acct_id = b.acct_id AND a.fpa_line = 'cash'
                            AND b.period_key = '2026-03' AND b.le_id = 'oe-cor'""")  # type: ignore[attr-defined]
    assert failures(warehouse, "bs_balanced") == 0  # the defect is invisible to the balance check
    assert failures(warehouse, "intercompany_nets_to_zero") > 0
    assert failures(warehouse, "cash_explained_by_cfo_cfi_cff") > 0


def test_personnel_gl_drift_fails(warehouse: object) -> None:
    warehouse.execute("""UPDATE erp_gl.journal_line j SET amount_dc = amount_dc + 1 FROM erp_master.gl_account a
                          WHERE a.acct_id = j.acct_id AND a.fpa_line = 'personnel'
                            AND (j.journal_id, j.line_no) = (SELECT journal_id, line_no FROM erp_gl.journal_line jj
                                 JOIN erp_master.gl_account aa USING (acct_id) WHERE aa.fpa_line = 'personnel'
                                 ORDER BY 1, 2 LIMIT 1)""")  # type: ignore[attr-defined]
    assert failures(warehouse, "personnel_gl_eq_hr") > 0


def test_headcount_break_fails(warehouse: object) -> None:
    warehouse.execute("UPDATE hr_core.headcount_monthly SET fte_closing = fte_closing + 1 WHERE period_key = '2026-05' "  # type: ignore[attr-defined]
                      "AND ctid = (SELECT min(ctid) FROM hr_core.headcount_monthly WHERE period_key = '2026-05')")
    assert failures(warehouse, "headcount_rollforward") > 0


def test_posting_in_an_open_month_fails(warehouse: object) -> None:
    warehouse.execute("""INSERT INTO erp_gl.journal_line SELECT journal_id || '-LATE', line_no, '2026-11', posting_date,
                          le_id, bu_id, cc_id, acct_id, amount_dc, currency, source_system
                          FROM erp_gl.journal_line LIMIT 1""")  # type: ignore[attr-defined]
    assert failures(warehouse, "periods_and_cutoff") > 0
