"""Corvane Energy Group (fictional): the named what-if scenarios Scenario Planning offers (owner, 19 Nov 2026: "add
what-ifs").

Each scenario is a set of driver changes, in % of the driver's latest month, kept in the warehouse's FP&A store
(``fpa_store.scenario_preset``) and read through the binding like every other row; the cockpit's driver bridge turns
them into EBITDA. The names and moves are planning assumptions of the fictional company's FP&A team, labelled as such
on the screen; they are not market forecasts.

Idempotent: a second run replaces the rows with the same ids.

    python dev_tools/seed_corvane_scenarios.py
"""

from __future__ import annotations

import os

TARGET_DB = "corvane_energy_group"

# (id, name, description, sort, [(driver, change in %)])
SCENARIOS = [
    (
        "OIL_SLUMP",
        "Oil price slump",
        "Brent falls a fifth and gas follows; the planning team's downside price case.",
        1,
        [("Brent", -20), ("Gas price", -10)],
    ),
    (
        "OIL_RALLY",
        "Supply shock rally",
        "A supply disruption lifts Brent and gas.",
        2,
        [("Brent", 15), ("Gas price", 10)],
    ),
    (
        "REFINING_SQUEEZE",
        "Refining margin squeeze",
        "Product cracks narrow by almost a third.",
        3,
        [("Crack spread", -30)],
    ),
    (
        "COST_SPIKE",
        "Cost inflation spike",
        "Service and material costs rise faster than planned.",
        4,
        [("Cost inflation", 6)],
    ),
    (
        "UPSTREAM_OUTAGE",
        "Upstream outage",
        "An unplanned outage takes 8% of upstream volume for the year.",
        5,
        [("Upstream production", -8)],
    ),
    (
        "DOWNTURN",
        "Combined downturn",
        "Lower oil and cracks, a little less volume and stickier costs at once.",
        6,
        [
            ("Brent", -15),
            ("Crack spread", -20),
            ("Upstream production", -3),
            ("Cost inflation", 3),
        ],
    ),
]

DDL = """
CREATE SCHEMA IF NOT EXISTS fpa_store;
CREATE TABLE IF NOT EXISTS fpa_store.scenario_preset (
    preset_id text NOT NULL,
    driver_label text NOT NULL,
    preset_name text NOT NULL,
    description text,
    change_pct numeric(8, 2) NOT NULL,
    sort_order integer NOT NULL,
    owner_name text,
    PRIMARY KEY (preset_id, driver_label)
);
COMMENT ON TABLE fpa_store.scenario_preset IS
  'Named what-if scenarios of the FP&A team: driver changes in % of the latest month (planning assumptions, not forecasts).';
"""


def _dsn(db: str) -> str:
    return (
        f"host={os.environ.get('POSTGRES_HOST', '127.0.0.1')} port={os.environ.get('POSTGRES_PORT', '5432')} "
        f"user={os.environ.get('POSTGRES_USER', 'postgres')} password={os.environ.get('POSTGRES_PASSWORD', '')} "
        f"dbname={db}"
    )


def seed() -> int:
    """Write the scenarios; the number of scenario rows afterwards."""
    import psycopg  # noqa: PLC0415

    with psycopg.connect(_dsn(TARGET_DB), autocommit=True) as c:
        c.execute(DDL)
        for sid, name, desc, sort, moves in SCENARIOS:
            c.execute(
                "DELETE FROM fpa_store.scenario_preset WHERE preset_id = %s", (sid,)
            )
            for drv, pct in moves:
                c.execute(
                    "INSERT INTO fpa_store.scenario_preset VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (sid, drv, name, desc, pct, sort, "Noor Haldane (FP&A Manager)"),
                )
        # the cockpit reads the warehouse through read-only roles; grant them like the store's other tables
        roles = [
            r[0]
            for r in c.execute(
                "SELECT rolname FROM pg_roles WHERE rolname LIKE 'ro\\_corvane%'"
            ).fetchall()
        ]
        for r in roles:
            c.execute(f'GRANT USAGE ON SCHEMA fpa_store TO "{r}"')
            c.execute(f'GRANT SELECT ON fpa_store.scenario_preset TO "{r}"')
        return int(
            c.execute("SELECT count(*) FROM fpa_store.scenario_preset").fetchone()[0]
        )


def main() -> None:
    print(f"Scenario presets: {seed()} rows")


if __name__ == "__main__":
    main()
