"""Corvane Energy Group (fictional): its treasury system, the source the Data operations tutorial connects for real.

Creates (again) the database ``corvane_treasury`` on the platform's Postgres, schema ``treasury``: the group's bank
accounts, their daily closing balances for the last 120 days and its FX deals. Synthetic and deterministic (seeded);
every bank, counterparty and figure is fictional. It is provisioned for Corvane (``tenancy.offer_source_database``: its
administrator may connect it) but **not** registered as a connection and not part of Corvane's sources: the tutorial in Admin → Data operations does that, step by step (connect, discover, pipeline, quality,
publish). Running this again resets it, so the tutorial can be followed again (remove the connection first).

    docker run --rm --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres -e PYTHONPATH=/app \\
        -v "$PWD":/app -w /app --entrypoint python auto-ontology:latest dev_tools/gen_corvane_treasury.py
"""

from __future__ import annotations

import os
import random
from datetime import date, timedelta
from decimal import Decimal

import psycopg

DB = "corvane_treasury"
ENTITIES = {"up": "Corvane Upstream", "dn": "Corvane Refining & Marketing", "mc": "Corvane Midstream & Corporate"}
BANKS = ["Halden Trust Bank", "Nordvik Merchant Bank", "Qurain National Bank"]  # fictional
CCY = {"USD": Decimal("1"), "EUR": Decimal("1.08"), "SAR": Decimal("0.2667")}
DAYS = 120


def _dsn(db: str) -> str:
    return (f"host={os.environ.get('POSTGRES_HOST', '127.0.0.1')} port={os.environ.get('POSTGRES_PORT', '5432')} "
            f"user={os.environ.get('POSTGRES_USER', 'postgres')} password={os.environ.get('POSTGRES_PASSWORD', '')} "
            f"dbname={db}")


def main() -> None:
    rng = random.Random(20261120)
    with psycopg.connect(_dsn("postgres"), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{DB}"')
        admin.execute(f"COMMENT ON DATABASE \"{DB}\" IS 'Corvane Energy Group treasury system: synthetic, fictional data.'")
    accounts = []
    for i, (eid, _) in enumerate(ENTITIES.items()):
        for j, ccy in enumerate(CCY):
            accounts.append((f"ACC-{eid.upper()}-{ccy}", BANKS[(i + j) % 3], ccy, eid,
                             "operating" if j == 0 else "collection" if j == 1 else "payroll"))
    today = date.today()
    with psycopg.connect(_dsn(DB)) as c:
        c.execute("CREATE SCHEMA treasury")
        c.execute("""CREATE TABLE treasury.bank_account (account_id text PRIMARY KEY, bank text NOT NULL,
                     currency text NOT NULL, entity_id text NOT NULL, account_type text NOT NULL)""")
        c.execute("""CREATE TABLE treasury.cash_balance_daily (account_id text NOT NULL REFERENCES treasury.bank_account,
                     business_date date NOT NULL, closing_balance numeric(18,2) NOT NULL,
                     closing_balance_usd numeric(18,2) NOT NULL, PRIMARY KEY (account_id, business_date))""")
        c.execute("""CREATE TABLE treasury.fx_deal (deal_id text PRIMARY KEY, trade_date date NOT NULL,
                     value_date date NOT NULL, entity_id text NOT NULL, buy_currency text NOT NULL,
                     sell_currency text NOT NULL, buy_amount numeric(18,2) NOT NULL, sell_amount numeric(18,2) NOT NULL,
                     rate numeric(12,6) NOT NULL, counterparty text NOT NULL)""")
        c.cursor().executemany("INSERT INTO treasury.bank_account VALUES (%s, %s, %s, %s, %s)", accounts)
        rows = []
        for acc, _, ccy, eid, kind in accounts:
            level = Decimal(rng.randint(8, 60) * 1_000_000) / (CCY[ccy] if ccy != "USD" else 1)
            bal = level
            for d in range(DAYS, 0, -1):
                day = today - timedelta(days=d)
                if day.weekday() >= 5:
                    continue
                bal = max(Decimal("250000"), bal * Decimal(str(1 + rng.gauss(0, 0.025)))).quantize(Decimal("0.01"))
                rows.append((acc, day, bal, (bal * CCY[ccy]).quantize(Decimal("0.01"))))
        c.cursor().executemany("INSERT INTO treasury.cash_balance_daily VALUES (%s, %s, %s, %s)", rows)
        deals = []
        for k in range(40):
            trade = today - timedelta(days=rng.randint(1, DAYS))
            eid = rng.choice(list(ENTITIES))
            sell = rng.choice(["EUR", "SAR"])
            usd = Decimal(rng.randint(1, 25) * 250_000)
            rate = (CCY[sell] * Decimal(str(1 + rng.gauss(0, 0.004)))).quantize(Decimal("0.000001"))
            deals.append((f"FX-{k + 1:04d}", trade, trade + timedelta(days=2), eid, "USD", sell, usd,
                          (usd / rate).quantize(Decimal("0.01")), rate, rng.choice(BANKS)))
        c.cursor().executemany("INSERT INTO treasury.fx_deal VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", deals)
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenancy.offer_source_database("corvane_energy_group", DB, "gen_corvane_treasury")
    print(f"{DB}: {len(accounts)} bank accounts, {len(rows)} daily balances, {len(deals)} FX deals")


if __name__ == "__main__":
    main()
