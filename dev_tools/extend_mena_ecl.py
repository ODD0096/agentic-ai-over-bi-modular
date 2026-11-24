"""Extend the Sahra Gulf Bank ECL dataset month by month from its latest snapshot.

Reads the latest month-end rows (CSV on stdin: snapshot_date, account_id, outstanding_balance,
ifrs9_stage, pd_12m, lgd, product_id, credit_limit) and writes INSERTs for the following month-ends
up to --until (default 2026-11-30) on stdout. The dynamics continue the generator's (gen_mena_ecl.py):
Q3 2026 stress (more Stage 1 -> 2 -> 3 migration, PDs still rising) easing in Oct-Nov 2026 (cures,
PDs flattening). Deterministic (seeded).

    psql -At -F, -c "<query>" | python3 extend_mena_ecl.py --until 2026-11-30 | psql
"""
import argparse
import calendar
import csv
import datetime as dt
import random
import sys

TENOR = {1: 7, 2: 1, 3: 15, 4: 3, 5: 25, 6: 5, 7: 3, 8: 5}
REVOLVING = (2, 4, 7)          # undrawn limit counts half in EAD
VOLATILE = (2, 7)              # trade finance and cards move both ways
# PD level relative to the start month, per following month: peak in Sep, easing after
PD_PATH = [1.035, 1.06, 1.07, 1.06, 1.05, 1.05, 1.05]
# migration pressure per following month (1 = the generator's base rate)
DRIFT = [1.5, 1.6, 1.4, 0.9, 0.8, 0.8, 0.8]
CURE = [0.965, 0.965, 0.96, 0.93, 0.92, 0.92, 0.92]  # u above this cures Stage 2 -> 1


def month_ends(start: dt.date, until: dt.date):
    y, m = start.year, start.month
    while True:
        m += 1
        if m > 12:
            y, m = y + 1, 1
        d = dt.date(y, m, calendar.monthrange(y, m)[1])
        if d > until:
            return
        yield d


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", default="2026-11-30")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    random.seed(args.seed)
    until = dt.date.fromisoformat(args.until)

    rows = [r for r in csv.reader(sys.stdin) if r]
    start = dt.date.fromisoformat(rows[0][0])
    dates = list(month_ends(start, until))
    out = []
    for date_s, acc, bal_s, stage_s, pd12_s, lgd_s, prod_s, limit_s in rows:
        bal, stage, pd12_0, lgd = float(bal_s), int(stage_s), float(pd12_s), float(lgd_s)
        prod, limit = int(prod_s), float(limit_s)
        tenor = TENOR[prod]
        for k, d in enumerate(dates):
            u = random.random()
            if stage == 1 and u < 0.010 * DRIFT[k]:
                stage = 2
            elif stage == 2 and u < 0.035 * DRIFT[k]:
                stage = 3
            elif stage == 2 and u > CURE[k]:
                stage = 1
            amort = random.uniform(0.92, 1.08) if prod in VOLATILE else random.uniform(0.985, 1.0)
            bal = max(bal * amort, 0)
            pd12 = min(pd12_0 * PD_PATH[k], 0.6) if pd12_0 < 1 else 1.0
            pdlt = min(1 - (1 - pd12) ** max(tenor, 1), 0.95)
            if stage == 3:
                pd_used, pd12_r, pdlt_r = 1.0, 1.0, 1.0
            elif stage == 2:
                pd_used, pd12_r, pdlt_r = pdlt, pd12, pdlt
            else:
                pd_used, pd12_r, pdlt_r = pd12, pd12, pdlt
            # a Stage 3 account that cured never comes back with PD 1: restart from a stressed PD
            if pd12_0 >= 1 and stage != 3:
                pd12_r, pdlt_r, pd_used = 0.15, 0.4, 0.4 if stage == 2 else 0.15
            ead = bal + (limit - bal) * (0.5 if prod in REVOLVING else 0.0)
            ecl = ead * pd_used * lgd
            dpd = 0 if stage == 1 else (random.randint(31, 89) if stage == 2 else random.randint(91, 360))
            out.append(f"('{d.isoformat()}','{acc}',{round(bal, 2)},{round(ead, 2)},{stage},{round(pd12_r, 6)},"
                       f"{round(pdlt_r, 6)},{lgd},{round(ecl, 2)},{dpd})")
    print("BEGIN;")
    for i in range(0, len(out), 500):
        print("INSERT INTO ecl_snapshot VALUES " + ",".join(out[i:i + 500]) + ";")
    print("COMMIT;")


if __name__ == "__main__":
    main()
