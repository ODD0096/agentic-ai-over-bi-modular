"""Dummy IFRS 9 ECL dataset for a fictional MENA bank (Sahra Gulf Bank).
Writes mena_ecl.sql (schema + rows) and dashboard_data.json."""
import calendar
import datetime as dt
import math
import random
import sys

random.seed(42)
out = sys.argv[1]

regions = [
    (1, "GCC", "United Arab Emirates", "AE"), (2, "GCC", "Saudi Arabia", "SA"),
    (3, "GCC", "Qatar", "QA"), (4, "GCC", "Kuwait", "KW"), (5, "GCC", "Oman", "OM"),
    (6, "GCC", "Bahrain", "BH"), (7, "Levant", "Jordan", "JO"),
    (8, "North Africa", "Egypt", "EG"), (9, "North Africa", "Morocco", "MA"),
]
region_w = [30, 25, 10, 8, 6, 5, 5, 7, 4]

# product: id, name, segment, (min,max) balance, base pd, lgd
products = [
    (1, "Corporate Term Loan", "Wholesale", (5e6, 120e6), 0.012, 0.40),
    (2, "Trade Finance", "Wholesale", (1e6, 40e6), 0.008, 0.30),
    (3, "Project Finance", "Wholesale", (20e6, 250e6), 0.015, 0.35),
    (4, "SME Working Capital", "SME", (0.2e6, 6e6), 0.035, 0.50),
    (5, "Residential Mortgage", "Retail", (0.4e6, 4e6), 0.010, 0.20),
    (6, "Personal Loan", "Retail", (20e3, 400e3), 0.040, 0.65),
    (7, "Credit Card", "Retail", (5e3, 120e3), 0.055, 0.80),
    (8, "Auto Loan", "Retail", (40e3, 350e3), 0.030, 0.45),
]
prod_w = [8, 6, 2, 12, 15, 25, 20, 12]
sectors = {"Wholesale": ["Oil & Gas", "Real Estate", "Construction", "Utilities", "Trading", "Hospitality", "Petrochemicals", "Logistics"],
           "SME": ["Trading", "Retail Trade", "Construction", "Food & Beverage", "Services", "Manufacturing"],
           "Retail": ["Individual"]}
corp_a = ["Al Waha", "Rimal", "Najm", "Sahel", "Barq", "Qamar", "Nakheel", "Diyar", "Marjan", "Falak", "Zahra", "Sadaf", "Bahr", "Jabal", "Noor", "Wadi", "Riyah", "Durra", "Thuraya", "Layan"]
corp_b = ["Holdings", "Contracting", "Trading", "Industries", "Energy", "Logistics", "Development", "Group", "Ventures", "Investments"]
first = ["Ahmed", "Fatima", "Omar", "Layla", "Youssef", "Mariam", "Khalid", "Noura", "Hassan", "Salma", "Tariq", "Huda", "Karim", "Rania", "Faisal", "Dina", "Ali", "Sara", "Majid", "Amal"]
last = ["Al Mansouri", "Haddad", "El Sayed", "Al Qahtani", "Nasser", "Khoury", "Al Hashimi", "Farouk", "Al Otaibi", "Benali", "Saleh", "Al Rashid", "Mahmoud", "Aziz", "Al Kuwari"]
ccy = {"AE": "AED", "SA": "SAR", "QA": "QAR", "KW": "KWD", "OM": "OMR", "BH": "BHD", "JO": "JOD", "EG": "EGP", "MA": "MAD"}

snapshots = []
for y, m in [(2025, 7), (2025, 8), (2025, 9), (2025, 10), (2025, 11), (2025, 12), (2026, 1), (2026, 2), (2026, 3), (2026, 4), (2026, 5), (2026, 6)]:
    snapshots.append(dt.date(y, m, calendar.monthrange(y, m)[1]))

customers, accounts, snaps = [], [], []
cust_id = 1000
names_used = set()
for a in range(1, 801):
    p = random.choices(products, prod_w)[0]
    r = random.choices(regions, region_w)[0]
    seg = p[2]
    cust_id += 1
    if seg == "Retail":
        name = f"{random.choice(first)} {random.choice(last)}"
    else:
        while True:
            name = f"{random.choice(corp_a)} {random.choice(corp_b)}" + (" LLC" if seg == "SME" else "")
            if name not in names_used:
                break
    names_used.add(name)
    customers.append((cust_id, name, seg, random.choice(sectors[seg]), r[0],
                      random.choice(["AA", "A", "BBB", "BB", "B"]) if seg != "Retail" else None))
    lo, hi = p[3]
    bal = math.exp(random.uniform(math.log(lo), math.log(hi)))
    limit = bal * random.uniform(1.0, 1.4)
    orig = dt.date(2025, 7, 1) - dt.timedelta(days=random.randint(90, 2500))
    tenor = {1: 7, 2: 1, 3: 15, 4: 3, 5: 25, 6: 5, 7: 3, 8: 5}[p[0]]
    mat = orig + dt.timedelta(days=int(365 * tenor * random.uniform(0.8, 1.2)))
    acc = f"SGB-{a:05d}"
    accounts.append((acc, cust_id, p[0], orig.isoformat(), max(mat, dt.date(2026, 7, 31)).isoformat(), "USD", round(limit, 2)))

    # stage path: mostly stage 1; a slice migrates over the months (Q2 deterioration)
    stage = random.choices([1, 2, 3], [86, 11, 3])[0]
    pd_mult = random.uniform(0.5, 1.8)
    for i, d in enumerate(snapshots):
        if i > 0:
            drift = 1.6 if i >= 9 else (1.2 if i >= 6 else 0.8)  # gradual build-up, Apr-Jun 2026 stress
            u = random.random()
            if stage == 1 and u < 0.010 * drift:
                stage = 2
            elif stage == 2 and u < 0.035 * drift:
                stage = 3
            elif stage == 2 and u > 0.96:
                stage = 1
            amort = random.uniform(0.985, 1.0) if p[0] not in (2, 7) else random.uniform(0.92, 1.08)
            bal = max(bal * amort, 0)
        pd12 = min(p[4] * pd_mult * (1 + 0.04 * max(i - 8, 0) + 0.01 * i), 0.6)
        pdlt = min(1 - (1 - pd12) ** max(tenor, 1), 0.95)
        lgd = p[5]
        if stage == 3:
            pd_used, pd12_r, pdlt_r = 1.0, 1.0, 1.0
        elif stage == 2:
            pd_used, pd12_r, pdlt_r = pdlt, pd12, pdlt
        else:
            pd_used, pd12_r, pdlt_r = pd12, pd12, pdlt
        ead = bal + (limit - bal) * (0.5 if p[0] in (2, 4, 7) else 0.0)
        ecl = ead * pd_used * lgd
        dpd = 0 if stage == 1 else (random.randint(31, 89) if stage == 2 else random.randint(91, 360))
        snaps.append((d.isoformat(), acc, round(bal, 2), round(ead, 2), stage, round(pd12_r, 6), round(pdlt_r, 6), lgd, round(ecl, 2), dpd))

def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"

sql = ["""
CREATE TABLE region (region_id INT PRIMARY KEY, region_name TEXT NOT NULL, country_name TEXT NOT NULL, country_code CHAR(2) NOT NULL);
COMMENT ON TABLE region IS 'Geographic regions and countries where Sahra Gulf Bank lends.';
CREATE TABLE product (product_id INT PRIMARY KEY, product_name TEXT NOT NULL, segment TEXT NOT NULL);
COMMENT ON TABLE product IS 'Credit products (loan types) offered by the bank, grouped into Wholesale, SME and Retail segments (portfolios).';
CREATE TABLE customer (customer_id INT PRIMARY KEY, customer_name TEXT NOT NULL, segment TEXT NOT NULL, sector TEXT NOT NULL, region_id INT NOT NULL REFERENCES region, internal_rating TEXT);
COMMENT ON TABLE customer IS 'Borrowers (obligors) of the bank.';
CREATE TABLE account (account_id TEXT PRIMARY KEY, customer_id INT NOT NULL REFERENCES customer, product_id INT NOT NULL REFERENCES product, origination_date DATE NOT NULL, maturity_date DATE NOT NULL, currency CHAR(3) NOT NULL, credit_limit NUMERIC(18,2) NOT NULL);
COMMENT ON TABLE account IS 'Loan accounts / facilities. Amounts in USD.';
CREATE TABLE ecl_snapshot (snapshot_date DATE NOT NULL, account_id TEXT NOT NULL REFERENCES account, outstanding_balance NUMERIC(18,2) NOT NULL, exposure_at_default NUMERIC(18,2) NOT NULL, ifrs9_stage INT NOT NULL CHECK (ifrs9_stage IN (1,2,3)), pd_12m NUMERIC(9,6) NOT NULL, pd_lifetime NUMERIC(9,6) NOT NULL, lgd NUMERIC(6,4) NOT NULL, ecl_amount NUMERIC(18,2) NOT NULL, days_past_due INT NOT NULL, PRIMARY KEY (snapshot_date, account_id));
COMMENT ON TABLE ecl_snapshot IS 'Month-end IFRS 9 ECL snapshot: one row per account per month-end, Jul 2025 to Jun 2026. Balances are point-in-time stocks, so NEVER sum them across snapshot dates: for exposure, outstanding or ECL at a moment, filter on one snapshot_date (the latest, 2026-06-30, unless the question names a date). Exposure = exposure_at_default (EAD); outstanding = outstanding_balance; ECL = ecl_amount = EAD x PD x LGD. ECL movement between two dates = total ecl_amount at the later date minus total ecl_amount at the earlier date. All amounts USD.';
COMMENT ON COLUMN ecl_snapshot.exposure_at_default IS 'Exposure at default (EAD) in USD: the credit exposure of the account.';
COMMENT ON COLUMN ecl_snapshot.ecl_amount IS 'Expected credit loss allowance in USD.';
COMMENT ON COLUMN ecl_snapshot.ifrs9_stage IS 'IFRS 9 stage: 1 performing, 2 significant increase in credit risk, 3 credit-impaired.';
"""]
for t, rows in [("region", regions), ("product", [x[:3] for x in products]), ("customer", customers), ("account", accounts), ("ecl_snapshot", snaps)]:
    for i in range(0, len(rows), 500):
        sql.append(f"INSERT INTO {t} VALUES " + ",".join("(" + ",".join(q(v) for v in r) + ")" for r in rows[i:i + 500]) + ";")
open(f"{out}/mena_ecl.sql", "w").write("\n".join(sql))
print(len(customers), len(accounts), len(snaps))
