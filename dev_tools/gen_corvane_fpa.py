"""Corvane Energy Group (fictional): the FP&A cockpit warehouse `corvane_energy_group`.

Every company, person, site, vendor and figure here is invented. The generator builds one Postgres database with one
schema per source system (10 schemas, 47 tables) whose low-level rows reconcile to the cockpit's story:

    FY26 group EBITDA (USD m): Budget FY26 v4 17,640 (locked) · LE-09 17,918 (published) · LE-10 17,927 (working)
    Jan-Oct actual 15,008 vs budget 14,704 (+304) · Oct 1,482 vs 1,471 · LE-10 Nov-Dec 2,919
    20 budget codes, 4,184 approved; actual YTD 3,368; open commitments 776.1

Deterministic (seeded); only the database `corvane_energy_group` (and, with --split, the five corvane_* source
copies) is touched.

    python dev_tools/gen_corvane_fpa.py --reset [--split] [--asof 2026-11-01]

Connection: POSTGRES_HOST / POSTGRES_PORT / POSTGRES_USER / POSTGRES_PASSWORD from the environment (.env).
The calendar is anchored to an October close (last closed month = the month before --asof, which must be a
1 November); --asof only moves the years.
"""

from __future__ import annotations

import argparse
import math
import os
import random
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

D = Decimal
Q4, Q3 = D("0.0001"), D("0.001")
TARGET_DB = "corvane_energy_group"
GL_LINES = 13997
SEED = 20261101
TZ = timezone(timedelta(hours=4))
SPLIT = {  # source database -> schemas copied into it (catalog-visible source systems)
    "corvane_erp_finance": ("erp_fin",),
    "corvane_procurement": ("proc",),
    "corvane_capex_projects": ("capex",),
    "corvane_ops_historian": ("ops", "daily_feed"),
    "corvane_market_hr": ("mkt", "hr"),
}

# the people of the story (fictional); the app accounts are created by scripts/corvane_app_setup.py
PEOPLE = {
    "cfo": ("Adrian Vossberg", "CFO"),
    "fpa_mgr": ("Noor Haldane", "FP&A Manager"),
    "analyst": ("Tarik Lemaire", "FP&A Analyst"),
    "controller": ("Sanne Okafor", "Financial Controller"),
    "budget_owner": ("Rui Castellan", "Budget Owner"),
    "bu_head": ("Dalia Ferreira", "BU Head Upstream"),
    "admin": ("Jonas Ekdahl", "Platform Administrator"),
    "audit": ("Ilse Varga", "Internal Audit"),
}


def q4(x) -> Decimal:
    return D(str(x)).quantize(Q4, ROUND_HALF_UP)


def q3(x) -> Decimal:
    return D(str(x)).quantize(Q3, ROUND_HALF_UP)


def split_exact(total: Decimal, weights: list[float], quant: Decimal = Q4) -> list[Decimal]:
    """Parts in proportion to the weights that add up to the total exactly (the last part takes the rounding)."""
    s = sum(weights)
    parts = [(total * D(repr(w / s))).quantize(quant, ROUND_HALF_UP) for w in weights[:-1]]
    parts.append(total - sum(parts))
    return parts


# --------------------------------------------------------------------------------------------- master data

ENTITIES = [("up", "Corvane Upstream", "Upstream", "Upstream"),
            ("dn", "Corvane Refining & Marketing", "Refining & Marketing", "Downstream"),
            ("mc", "Corvane Midstream & Corporate", "Midstream & Corporate", "Midstream")]
REGIONS = [("gulf", "Gulf"), ("naf", "North Africa"), ("nsea", "North Sea")]

ACCOUNTS = [  # account_id, name, class, sign, controllable
    ("400100", "Crude sales", "Revenue", 1, False), ("400200", "Gas sales", "Revenue", 1, False),
    ("410100", "Refined product sales", "Revenue", 1, False), ("410200", "Retail fuel sales", "Revenue", 1, False),
    ("420100", "Pipeline and terminal tariffs", "Revenue", 1, False),
    ("420200", "Gas processing fees", "Revenue", 1, False),
    ("500100", "Crude purchases", "Cost of sales", -1, False),
    ("500200", "Product purchases", "Cost of sales", -1, False),
    ("610100", "Lifting and field operations", "Operating cost", -1, True),
    ("610200", "Well services", "Operating cost", -1, True),
    ("610300", "Maintenance and turnaround", "Operating cost", -1, True),
    ("620100", "Plant and retail operations", "Operating cost", -1, True),
    ("620200", "Utilities and fuel", "Operating cost", -1, False),
    ("630100", "Pipeline and gas plant operations", "Operating cost", -1, True),
    ("640100", "Transport and third-party tariffs", "Operating cost", -1, False),
    ("650100", "Royalties", "Operating cost", -1, False),
    ("690100", "Staff costs", "G&A", -1, True), ("690200", "Corporate services", "G&A", -1, True),
    ("690300", "IT and systems", "G&A", -1, True),
]
ACC = {a[0]: a for a in ACCOUNTS}

ASSETS = [  # asset_id, name, entity, region, unit, type
    ("FLD-A", "Field A", "up", "gulf", "kboe/d", "field"), ("FLD-B", "Field B", "up", "gulf", "kboe/d", "field"),
    ("FLD-C", "Field C (JV 35%)", "up", "naf", "kboe/d", "field"),
    ("FLD-D", "Field D (JV 40%)", "up", "nsea", "kboe/d", "field"),
    ("REF-CDU1", "CDU-1 crude unit", "dn", "gulf", "kbbl/d", "refinery"),
    ("REF-FCC1", "FCC-1 cracker", "dn", "gulf", "kbbl/d", "refinery"),
    ("RTL-N", "Retail North", "dn", "gulf", "ML", "retail"), ("RTL-C", "Retail Coastal", "dn", "gulf", "ML", "retail"),
    ("GP-1", "Wadi Sel gas plant", "mc", "naf", "MMscfd", "gas_plant"),
    ("PL-1", "Crude export pipeline", "mc", "naf", "kbbl/d", "pipeline"),
]

# budget code, name, entity, region, spend type, approved FY budget, actual Jan-Oct, open commitments (USD m)
CODES = [
    ("UP-FA-OP", "Field A operations", "up", "gulf", "Opex", 610, D("518"), D("96")),
    ("UP-FB-OP", "Field B operations", "up", "gulf", "Opex", 520, D("470"), D("97.4")),
    ("UP-JVC", "Field C operations (JV share)", "up", "naf", "Opex", 217, D("192.5"), D("30")),
    ("UP-JVD", "Field D operations (JV share)", "up", "nsea", "Opex", 168, D("130"), D("30")),
    ("UP-EXP", "Exploration and appraisal", "up", "gulf", "Opex", 140, D("98"), D("25")),
    ("DS-CDU", "CDU-1 operations", "dn", "gulf", "Opex", 300, D("295"), D("61")),
    ("DS-FCC", "FCC-1 operations", "dn", "gulf", "Opex", 260, D("233.1"), D("52")),
    ("DS-RTN", "Retail North", "dn", "gulf", "Opex", 210, D("163.8"), D("36")),
    ("DS-RTC", "Retail Coastal", "dn", "gulf", "Opex", 190, D("158"), D("34")),
    ("MS-GP", "Gas plant operations", "mc", "naf", "Opex", 190, D("147"), D("37.2")),
    ("MS-TRM", "Export terminal operations", "mc", "naf", "Opex", 95, D("72"), D("16.5")),
    ("CO-GA", "Corporate G&A", "mc", "gulf", "Opex", 265, D("225"), D("26")),
    ("CO-IT", "Corporate IT", "mc", "gulf", "Opex", 150, D("125"), D("31")),
    ("AFE-UP-2240", "Field A infill wells", "up", "gulf", "Capex", 520, D("345.1"), D("142")),
    ("AFE-UP-2291", "Field B well intervention", "up", "gulf", "Capex", 42, D("35.3"), D("12.5")),
    ("AFE-UP-2302", "Field B new well B-21", "up", "gulf", "Capex", 64, D("3"), D("4")),
    ("AFE-DS-3318", "Tank farm upgrade", "dn", "naf", "Capex", 12, D("11"), D("2.1")),
    ("AFE-DS-3310", "CDU-1 turnaround", "dn", "gulf", "Capex", 67, D("22"), D("19.2")),
    ("AFE-MS-1102", "Compressor upgrade", "mc", "gulf", "Capex", 128, D("106.2"), D("18.2")),
    ("AFE-MS-1107", "Metering upgrade", "mc", "naf", "Capex", 36, D("18"), D("6")),
]
# the budget owner of each code (owner, 22 Nov 2026: "the owner must be with it"): the role that answers for the
# code's spend, as the ERP's budget master holds it — the asset or function head for an opex code, the project manager
# for an AFE
BUDGET_OWNER = {
    "UP-FA-OP": "Field A Asset Manager", "UP-FB-OP": "Field B Asset Manager",
    "UP-JVC": "Non-operated JV Manager", "UP-JVD": "Non-operated JV Manager",
    "UP-EXP": "Exploration Manager", "DS-CDU": "Refinery Operations Manager", "DS-FCC": "Refinery Operations Manager",
    "DS-RTN": "Retail Network Manager", "DS-RTC": "Retail Network Manager", "MS-GP": "Gas Plant Manager",
    "MS-TRM": "Terminal Manager", "CO-GA": "Head of Corporate Services", "CO-IT": "Chief Information Officer",
    "AFE-UP-2240": "Wells Project Manager", "AFE-UP-2291": "Wells Project Manager",
    "AFE-UP-2302": "Wells Project Manager", "AFE-DS-3318": "Refinery Projects Manager",
    "AFE-DS-3310": "Turnaround Manager", "AFE-MS-1102": "Midstream Projects Manager",
    "AFE-MS-1107": "Midstream Projects Manager",
}
AFE_INFO = {  # phase, physical progress %
    "AFE-UP-2240": ("Execution", 68), "AFE-UP-2291": ("Execution", 70), "AFE-UP-2302": ("Design", 5),
    "AFE-DS-3318": ("Execution", 88), "AFE-DS-3310": ("Design", 40), "AFE-MS-1102": ("Execution", 71),
    "AFE-MS-1107": ("Execution", 45),
}
AFE_WINDOW = {  # (years after the budget year, month) of the project's first and last month
    "AFE-UP-2240": ((0, 1), (1, 6)), "AFE-UP-2291": ((0, 3), (1, 1)), "AFE-UP-2302": ((0, 6), (1, 12)),
    "AFE-DS-3318": ((0, 2), (0, 12)), "AFE-DS-3310": ((0, 4), (1, 3)), "AFE-MS-1102": ((0, 1), (1, 2)),
    "AFE-MS-1107": ((0, 5), (1, 4)),
}

# cost centre, name, entity, region, budget code, asset, controllable accounts with weights
CCS = [
    ("UP-FA", "Field A Operations", "up", "gulf", "UP-FA-OP", "FLD-A", {"610100": .5, "610200": .22, "610300": .18, "690100": .06, "690200": .04}),
    ("UP-FB", "Field B Operations", "up", "gulf", "UP-FB-OP", "FLD-B", {"610100": .5, "610200": .22, "610300": .18, "690100": .06, "690200": .04}),
    ("UP-FC", "Field C (JV 35%)", "up", "naf", "UP-JVC", "FLD-C", {"610100": .55, "610200": .18, "610300": .18, "690100": .05, "690200": .04}),
    ("UP-FD", "Field D (JV 40%)", "up", "nsea", "UP-JVD", "FLD-D", {"610100": .55, "610200": .18, "610300": .18, "690100": .05, "690200": .04}),
    ("UP-EX", "Exploration and Appraisal", "up", "gulf", "UP-EXP", None, {"610100": .5, "610200": .35, "690100": .1, "690200": .05}),
    ("DS-CDU", "CDU-1 Operations", "dn", "gulf", "DS-CDU", "REF-CDU1", {"620100": .55, "610300": .35, "690100": .07, "690300": .03}),
    ("DS-FCC", "FCC-1 Operations", "dn", "gulf", "DS-FCC", "REF-FCC1", {"620100": .55, "610300": .35, "690100": .07, "690300": .03}),
    ("DS-RTN", "Retail North", "dn", "gulf", "DS-RTN", "RTL-N", {"620100": .62, "690100": .26, "690200": .07, "690300": .05}),
    ("DS-RTC", "Retail Coastal", "dn", "gulf", "DS-RTC", "RTL-C", {"620100": .62, "690100": .26, "690200": .07, "690300": .05}),
    ("DS-TRD", "Trading and Supply", "dn", "gulf", None, None, {}),
    ("MS-GP", "Gas Plant Operations", "mc", "naf", "MS-GP", "GP-1", {"630100": .62, "610300": .28, "690100": .06, "690300": .04}),
    ("MS-TRM", "Export Terminal and Pipeline", "mc", "naf", "MS-TRM", "PL-1", {"630100": .8, "610300": .14, "690100": .06}),
    ("CO-GA", "Corporate G&A", "mc", "gulf", "CO-GA", None, {"690100": .47, "690200": .45, "690300": .08}),
    ("CO-IT", "Corporate IT", "mc", "gulf", "CO-IT", None, {"690300": .85, "690100": .15}),
]
CC_ENTITY = {c[0]: c[2] for c in CCS}
CODE_CC = {c[4]: c[0] for c in CCS if c[4]}

# non-controllable combos per entity: kind, account, cost centre, weight
COMBOS = {
    "rev": {"up": [("400100", "UP-FA", .24), ("400200", "UP-FA", .06), ("400100", "UP-FB", .23),
                   ("400200", "UP-FB", .07), ("400100", "UP-FC", .19), ("400100", "UP-FD", .14),
                   ("400200", "UP-FD", .07)],
            "dn": [("410100", "DS-TRD", .6), ("410200", "DS-RTN", .22), ("410200", "DS-RTC", .18)],
            "mc": [("420100", "MS-TRM", .45), ("420200", "MS-GP", .55)]},
    "cos": {"dn": [("500100", "DS-CDU", .55), ("500100", "DS-FCC", .25), ("500200", "DS-RTN", .11),
                   ("500200", "DS-RTC", .09)]},
    "nc": {"up": [("650100", "UP-FA", .28), ("650100", "UP-FB", .27), ("650100", "UP-FC", .15),
                  ("650100", "UP-FD", .1), ("640100", "UP-FA", .07), ("640100", "UP-FB", .07),
                  ("640100", "UP-FC", .03), ("620200", "UP-FC", .02), ("620200", "UP-FD", .01)],
           "dn": [("620200", "DS-CDU", .5), ("620200", "DS-FCC", .3), ("640100", "DS-TRD", .14),
                  ("640100", "DS-RTN", .03), ("640100", "DS-RTC", .03)],
           "mc": [("620200", "MS-GP", 1.0)]},
}

VENDORS = ["Halvard Pump Services", "Orrin Drilling Supply", "Meridel Valve Works", "Saltmere Logistics",
           "Kestrow Engineering", "Brannock Compression", "Tellvane Catalysts", "Dunmore Instruments",
           "Quillon IT Services", "Asterby Marine", "Corlett Scaffolding", "Ferrand Chemicals",
           "Ostrava Pipe & Coating", "Velmont Inspection", "Rinaldi Electrical", "Pemberly Facility Services",
           "Gorse Field Services", "Hollins Wireline", "Sabri Fabrication", "Torvik Turbines",
           "Lindqvist Consulting", "Mareth Transport", "Ashgrove Safety", "Nolan Tank Services"]


# --------------------------------------------------------------------------------------------- the story

def calendar(asof: date) -> dict:
    if asof.month != 11 or asof.day != 1:
        raise SystemExit("--asof must be a 1 November: the story is anchored to an October close.")
    y = asof.year
    months = [date(y - 2 + i // 12, i % 12 + 1, 1) for i in range(36)]
    return {"y": y, "yy": f"{y % 100:02d}", "months": months, "closed": months[:34], "asof": asof}


# The group's seasonal shape (owner, 19 Nov 2026: "regenerate the history with real seasonal patterns, FY26 fixed"):
# each month's EBITDA against the year's average, from FY26 itself (Jan-Oct actuals, Nov-Dec of LE-10), so the two
# history years carry the same season the forecast engines are tested on: a May peak (spring prices, before the summer
# turnaround), June-July lower (turnaround season), a weak October and year end.
FY_ACTUAL = ("1504", "1503", "1492", "1499", "1538", "1488", "1490", "1503", "1509", "1482")


def season() -> list[float]:
    """The month-of-year shape: FY26's months (Jan-Oct actual, Nov-Dec LE-10) over their average, minus one."""
    year = [float(v) for v in FY_ACTUAL] + [1453.0, 1466.0]
    mean = sum(year) / 12
    return [v / mean - 1 for v in year]


LEGACY_MONTHS = 24  # the two years before the ERP, from the legacy reporting archive (the predictions and their drivers, fpa_series only)


def ocf_series(ebitda: list[Decimal], revenue: list[Decimal], cos: list[Decimal], opex: list[Decimal]) -> list[Decimal]:
    """Operating cash flow by month: EBITDA − the change in working capital, by the cockpit statements' rule
    (receivables 45 days of revenue, inventory 20 days of cost of sales, payables a month of costs; amounts with their
    P&L sign); the first month has no change before it."""
    def nwc(i: int) -> Decimal:
        return revenue[i] * 45 / 30 + (-cos[i]) * 20 / 30 - (-(cos[i] + opex[i]))

    return [q3(ebitda[i] - (nwc(i) - nwc(i - 1) if i else 0)) for i in range(len(ebitda))]


# what happened in the years before the ERP (owner, 20 Nov 2026: "a more realistic history"): month of the legacy archive
# (0 = January four years back) -> EBITDA factor, revenue factor, Brent factor, upstream production change (kboe/d).
# Named and fixed, so a forecast trained on these years has met a price spike, a dip, an outage and a turnaround.
LEGACY_EVENTS = {
    2: (1.12, 1.10, 1.22, 0), 3: (1.24, 1.18, 1.34, 0), 4: (1.27, 1.20, 1.38, 0), 5: (1.22, 1.17, 1.31, 0),  # 2022 spike
    6: (1.12, 1.09, 1.16, 0), 7: (1.07, 1.05, 1.09, 0), 8: (1.03, 1.02, 1.04, 0),  # the spike eases
    12: (0.90, 0.93, 0.86, 0), 13: (0.87, 0.91, 0.82, 0), 14: (0.92, 0.95, 0.88, 0),  # 2023 price dip
    19: (0.86, 0.93, 1.0, -38),  # August 2023: Field A unplanned outage
    22: (0.94, 0.98, 1.0, -6),  # November 2023: refinery turnaround
}


def legacy_series(revenue_first_year: list[float], ebitda_first_year: list[float],
                  opex_first_year: list[float] | None = None) -> dict[str, list[Decimal]]:
    """The predictions' months before the ERP (LEGACY_MONTHS, oldest first): group EBITDA on the same season and 4% a
    year growth as the ledger's history, the segments at their usual shares, revenue at the first ledger year's ratio
    to EBITDA, upstream production on the ledger's own path extended backwards."""
    s = season()
    level = sum(float(v) for v in FY_ACTUAL) / 10
    ratio = sum(revenue_first_year) / sum(ebitda_first_year)
    g, up, dn, mc, rev, prod, opx, ocf = [], [], [], [], [], [], [], []
    for k in range(LEGACY_MONTHS):
        i = k - LEGACY_MONTHS  # months before the first ledger month
        f_e, f_r, _f_b, d_prod = LEGACY_EVENTS.get(k, (1.0, 1.0, 1.0, 0))
        v = q3(level * 1.04 ** ((i - 29.5) / 12) * (1 + s[i % 12]) * (1 + 0.004 * math.sin(1.7 * i)) * f_e)
        u, d = q3(v * D(".851")), q3(v * D(".090"))
        g.append(v)
        up.append(u)
        dn.append(d)
        mc.append(v - u - d)
        rev.append(q3(v / D(repr(f_e)) * D(repr(ratio * f_r))))
        prod.append(q3(max(340.0, 405 + 22 * i / 33 + 3.2 * math.sin(i / 1.7) + d_prod)))
        # operating costs: the first ledger year's month, 3.5% a year less for each year back
        if opex_first_year:
            opx.append(q3(opex_first_year[i % 12] / 1.035 ** ((-i - 1) // 12 + 1)))
        # cash flow: EBITDA less the receivables built by the revenue's change (45 days); no ledger before the ERP
        prev_rev = rev[-2] if len(rev) > 1 else rev[-1]
        ocf.append(q3(v - (rev[-1] - prev_rev) * D("1.5")))
    out = {"group_ebitda_monthly": g, "ebitda_up_monthly": up, "ebitda_dn_monthly": dn, "ebitda_mc_monthly": mc,
           "group_revenue_monthly": rev, "upstream_production_monthly": prod, "operating_cash_flow_monthly": ocf}
    if opx:
        out["group_opex_monthly"] = opx
    return out


def legacy_back(first_year: list[float], growth: float, wobble: float = 0.0) -> list[float]:
    """A driver's months before the ERP (LEGACY_MONTHS, oldest first) from the legacy archive: the first ledger year's
    month, ``growth`` a year less for each year back, with a small deterministic wobble (no random draws, so every
    other table keeps its numbers)."""
    out = []
    for k in range(LEGACY_MONTHS):
        i = k - LEGACY_MONTHS
        out.append(first_year[i % 12] / (1 + growth) ** ((-i - 1) // 12 + 1) * (1 + wobble * math.sin(1.3 * i)))
    return out


def group_actuals(rng: random.Random) -> list[Decimal]:
    """34 months of group EBITDA (USD m): two years of history and FY Jan-Oct, which adds up to 15,008.

    The two history years follow the FY26 season on a level growing 4% a year into this year's, with a small
    month-to-month wobble: a series the engines can learn, not a random walk. The earlier random draws are still made,
    so every other table of the warehouse draws the same numbers as before."""
    old = [D("1343.061"), D("1392.14"), D("1343.37")]
    for i in range(3, 24):
        old.append(q3(1352 + 34 * math.sin(i / 2.3) + 10 * (i / 24) + rng.uniform(-14, 14)))
    s = season()
    # a level growing steadily (4% a year) into this year's: FY26's average sits at month 29.5 of the 34
    level = sum(float(v) for v in FY_ACTUAL[:10]) / 10  # the FY26 average, Jan-Oct
    hist = [
        q3(level * 1.04 ** ((i - 29.5) / 12) * (1 + s[i % 12]) * (1 + 0.004 * math.sin(1.7 * i)))
        for i in range(24)
    ]
    del old  # the draws above are kept only so every later table draws the same random numbers
    fy = [D(v) for v in FY_ACTUAL]
    assert sum(fy) == D("15008")
    return hist + fy


BUDGET_FY = [D(v) for v in ("1466", "1469", "1471", "1472", "1471", "1471", "1471", "1471", "1471", "1471",
                            "1468", "1468")]  # 14,704 Jan-Oct + 2,936 Nov-Dec = 17,640
LE10_OPEN = [D("1453"), D("1466")]  # Nov, Dec: 2,919
LE09_OPEN = [D("1466"), D("1458"), D("1468")]  # Oct, Nov, Dec: 4,392 (+ Jan-Sep actual 13,526 = 17,918)


def entity_split(group: list[Decimal], totals: dict[str, Decimal]) -> dict[str, list[Decimal]]:
    """Each entity's months in proportion to the group's, exact to its period total; Midstream & Corporate is the
    remainder so every month adds up to the group."""
    g = sum(group)
    assert g == sum(totals.values()), (g, totals)
    out: dict[str, list[Decimal]] = {}
    for e in ("up", "dn"):
        vals = [(m * totals[e] / g).quantize(Q3, ROUND_HALF_UP) for m in group[:-1]]
        out[e] = vals + [totals[e] - sum(vals)]
    out["mc"] = [group[i] - out["up"][i] - out["dn"][i] for i in range(len(group))]
    return out


def spread(total: Decimal, n: int, rng: random.Random | None, noise: float = .06,
           shape: list[float] | None = None) -> list[Decimal]:
    w = [(shape[i] if shape else 1.0) * (1 + (rng.uniform(-noise, noise) if rng else 0)) for i in range(n)]
    return split_exact(total, w)


def period_combos(E: dict[str, list[Decimal]], ctrl: dict[str, list[Decimal]], cos: dict[str, list[Decimal]],
                  nc: dict[str, list[Decimal]], rng: random.Random | None) -> list[dict[tuple[str, str], Decimal]]:
    """Per month: the amount (positive, USD m) of every (account, cost centre). Revenue is what the entity's EBITDA
    and costs add up to, so EBITDA = revenue - costs holds exactly per entity and month."""
    n = len(E["up"])
    out = []
    for m in range(n):
        row: dict[tuple[str, str], Decimal] = {}

        def put(acc, cc, amt):
            assert amt > 0, (acc, cc, amt)
            row[(acc, cc)] = row.get((acc, cc), D(0)) + amt

        for e in ("up", "dn", "mc"):
            ctrl_e = D(0)
            for cc in CCS:
                if cc[2] != e or not cc[6]:
                    continue
                amt = ctrl[cc[0]][m]
                ctrl_e += amt
                for (acc, _w), part in zip(cc[6].items(), split_exact(amt, list(cc[6].values()))):
                    put(acc, cc[0], part)
            cos_e = cos.get(e, [D(0)] * n)[m]
            for kind, amt in (("cos", cos_e), ("nc", nc[e][m])):
                combos = COMBOS[kind].get(e, [])
                if not combos:
                    continue
                ws = [w * (1 + (rng.uniform(-.04, .04) if rng else 0)) for *_x, w in combos]
                for (acc, cc, _w), part in zip(combos, split_exact(amt, ws)):
                    put(acc, cc, part)
            rev = E[e][m] + ctrl_e + cos_e + nc[e][m]
            combos = COMBOS["rev"][e]
            ws = [w * (1 + (rng.uniform(-.04, .04) if rng else 0)) for *_x, w in combos]
            for (acc, cc, _w), part in zip(combos, split_exact(rev, ws)):
                put(acc, cc, part)
        out.append(row)
    return out


def ctrl_plan(n: int, factor: Decimal = D(1), months_of_year: int = 12) -> dict[str, list[Decimal]]:
    """Controllable spend per cost centre as planned: the approved budget evenly over the year."""
    out = {}
    for code, *_r in CODES:
        if code not in CODE_CC:
            continue
        approved = D(next(c[5] for c in CODES if c[0] == code)) * factor
        out[CODE_CC[code]] = spread(q4(approved * n / months_of_year), n, None)
    return out


def build_story(cal: dict, rng: random.Random) -> dict:
    """Entity-month EBITDA, costs and revenue for the actuals and every plan version."""
    closed = cal["closed"]
    g_act = group_actuals(rng)
    # history: shares around 85 / 9 / 6 %
    hist_e = {e: [] for e in ("up", "dn", "mc")}
    for g in g_act[:24]:
        # the segments' shares move a little from month to month (the draws kept, a tenth of their former spread)
        up = q3(g * D(repr(.851 + rng.uniform(-.006, .006) / 10)))
        dn = q3(g * D(repr(.090 + rng.uniform(-.004, .004) / 10)))
        hist_e["up"].append(up)
        hist_e["dn"].append(dn)
        hist_e["mc"].append(g - up - dn)
    fy_e = entity_split(g_act[24:], {"up": D("12778"), "dn": D("1346"), "mc": D("884")})
    E_act = {e: hist_e[e] + fy_e[e] for e in hist_e}

    # controllable spend: history at 92 % / 96 % of this year's budget, this year to the code's actual
    ctrl_act: dict[str, list[Decimal]] = {}
    for code, _n, _e, _r, st, approved, actual, _com in CODES:
        if st != "Opex":
            continue
        cc = CODE_CC[code]
        h24 = spread(D(approved) * D(".92"), 12, rng)
        h25 = spread(D(approved) * D(".96"), 12, rng)
        shape = [1.0] * 7 + [1.43] * 3 if code == "DS-CDU" else None
        ctrl_act[cc] = h24 + h25 + spread(actual, 10, rng, shape=shape)
    cos_act = {"dn": spread(D("6800"), 12, rng) + spread(D("7020"), 12, rng) + spread(D("5960"), 10, rng)}
    nc_act = {"dn": spread(D("221"), 12, rng) + spread(D("228"), 12, rng) + spread(D("194.1"), 10, rng),
              "mc": spread(D("52"), 12, rng) + spread(D("54"), 12, rng) + spread(D("47"), 10, rng)}
    # Upstream non-controllable costs (royalties, transport) close the revenue: Jan-Oct revenue = 28,050
    up_nc_fy = D("28050") - D("15008") - sum(sum(v[24:]) for v in ctrl_act.values()) - D("5960") - D("194.1") - D("47")
    nc_act["up"] = spread(D("4520"), 12, rng) + spread(D("4650"), 12, rng) + spread(up_nc_fy, 10, rng)
    actual = period_combos(E_act, ctrl_act, cos_act, nc_act, rng)

    # plan versions (12 months each)
    versions = {}
    for vid, fy_total, factor in ((f"BUD-{(cal['y'] - 2) % 100:02d}", D("16150"), D(".93")),
                                  (f"BUD-{(cal['y'] - 1) % 100:02d}", D("16620"), D(".97"))):
        g = spread(fy_total, 12, None, shape=[1 + .01 * math.sin(i) for i in range(12)])
        E = entity_split(g, {"up": (fy_total * D(".852")).quantize(Q3), "dn": (fy_total * D(".089")).quantize(Q3),
                             "mc": fy_total - (fy_total * D(".852")).quantize(Q3) - (fy_total * D(".089")).quantize(Q3)})
        cos = {"dn": spread(D("6900") if factor < 1 and fy_total < D("16500") else D("7050"), 12, None)}
        nc = {"dn": spread(D("220"), 12, None), "mc": spread(D("50"), 12, None), "up": spread(D("3800"), 12, None)}
        versions[vid] = period_combos(E, ctrl_plan(12, factor), cos, nc, None)
    # Budget FY26 v4: 17,640; revenue 32,350
    b_ytd = entity_split(BUDGET_FY[:10], {"up": D("12403"), "dn": D("1430"), "mc": D("871")})
    b_open = entity_split(BUDGET_FY[10:], {"up": D("2477"), "dn": D("286"), "mc": D("173")})
    E_b = {e: b_ytd[e] + b_open[e] for e in b_ytd}
    nc_b = {"dn": spread(D("230"), 12, None), "mc": spread(D("55"), 12, None)}
    nc_b["up"] = spread(D("32350") - D("17640") - D("3315") - D("7150") - D("230") - D("55"), 12, None)
    versions[f"BUD-{cal['yy']}"] = period_combos(E_b, ctrl_plan(12), {"dn": spread(D("7150"), 12, None)}, nc_b, None)
    # LE-10 (working): Jan-Oct actual + Nov-Dec 2,919 (revenue 5,355)
    E_10 = entity_split(LE10_OPEN, {"up": D("2468"), "dn": D("264"), "mc": D("187")})
    ctrl_10 = ctrl_plan(2)
    nc_10 = {"dn": spread(D("40"), 2, None), "mc": spread(D("10"), 2, None)}
    nc_10["up"] = spread(D("5355") - D("2919") - sum(sum(v) for v in ctrl_10.values()) - D("1190") - D("50"), 2, None)
    versions["LE-10"] = actual[24:34] + period_combos(E_10, ctrl_10, {"dn": spread(D("1190"), 2, None)}, nc_10, None)
    # LE-09 (published): Jan-Sep actual + Oct-Dec 4,392
    E_09 = entity_split(LE09_OPEN, {"up": D("3713"), "dn": D("398"), "mc": D("281")})
    nc_09 = {"dn": spread(D("58"), 3, None), "mc": spread(D("14"), 3, None), "up": spread(D("1000"), 3, None)}
    versions["LE-09"] = actual[24:33] + period_combos(E_09, ctrl_plan(3), {"dn": spread(D("1780"), 3, None)}, nc_09, None)
    # LE-01..LE-08, the forecast's track record (owner, 20 Nov 2026): each month's estimate holds the closed months'
    # actuals and, for the open months, the budget moved towards what LE-09 knew, a ninth further each month. No random
    # draws: every other figure stays as it was.
    bud, le9 = versions[f"BUD-{cal['yy']}"], versions["LE-09"]
    for k in range(1, 9):
        w = D(k) / D(9)
        later = [{key: q4(bud[m].get(key, D(0)) * (1 - w) + le9[m].get(key, D(0)) * w) for key in set(bud[m]) | set(le9[m])}
                 for m in range(k, 12)]
        versions[f"LE-{k:02d}"] = actual[24:24 + k] + later
    return {"E_act": E_act, "actual": actual, "versions": versions}


# --------------------------------------------------------------------------------------------- tables

def T(cols: str) -> list[tuple[str, str]]:
    import re  # noqa: PLC0415

    return [tuple(c.strip().split(" ", 1)) for c in re.split(r",(?![^(]*\))", cols)]  # type: ignore[misc]


def generate(asof: date = date(2026, 11, 1), loads_until: date | None = None) -> dict[str, tuple[list[tuple[str, str]], list[tuple]]]:
    rng = random.Random(SEED)
    cal = calendar(asof)
    y, yy, months, closed = cal["y"], cal["yy"], cal["months"], cal["closed"]
    story = build_story(cal, rng)
    tables: dict[str, tuple[list[tuple[str, str]], list[tuple]]] = {}

    def add(name, cols, rows):
        tables[name] = (T(cols), rows)

    def ym(d: date, months_add: int = 0) -> date:
        i = d.year * 12 + d.month - 1 + months_add
        return date(i // 12, i % 12 + 1, 1)

    def month_end(d: date) -> date:
        return ym(d, 1) - timedelta(days=1)

    # erp_fin -----------------------------------------------------------------------------------------
    add("erp_fin.legal_entity", "entity_id text, entity_name text, entity_short_name text, segment text",
        [tuple(e) for e in ENTITIES])
    add("erp_fin.region", "region_id text, region_name text", REGIONS)
    add("erp_fin.cost_centre", "cost_centre_id text, cost_centre_name text, entity_id text, region_id text, "
        "budget_code text, asset_id text", [c[:6] for c in CCS])
    add("erp_fin.gl_account", "account_id text, account_name text, account_class text, pl_sign bigint, "
        "is_controllable boolean", ACCOUNTS)
    gl_rows, doc = [], 5100000000
    keys = [(mi, k) for mi, combos in enumerate(story["actual"]) for k in sorted(combos)]
    counts = [rng.randint(3, 7) for _ in keys]
    gap = GL_LINES - sum(counts)
    for i in range(abs(gap)):  # spread the difference so the ledger has exactly GL_LINES lines
        counts[(i * 7919) % len(counts)] += 1 if gap > 0 else -1
    assert min(counts) >= 1
    n_of = dict(zip(keys, counts))
    for mi, combos in enumerate(story["actual"]):
        period = closed[mi]
        last = month_end(period)
        for (acc, cc), amt in sorted(combos.items()):
            n = n_of[(mi, (acc, cc))]
            parts = split_exact(amt, [rng.uniform(.3, 1.7) for _ in range(n)])
            sign = ACC[acc][3]
            for part in parts:
                doc += rng.randint(1, 9)
                day = period + timedelta(days=rng.randint(0, (last - period).days))
                vendor = f"V-{rng.randint(1, 24):04d}" if ACC[acc][2] != "Revenue" else None
                text = f"{ACC[acc][1]} · {cc}" + (f" · {vendor}" if vendor else "")
                gl_rows.append((str(doc), day, period, acc, cc, part, text, ACC[acc][2], part * sign))
    add("erp_fin.gl_line", "document_id text, posting_date date, fiscal_period date, account_id text, "
        "cost_centre_id text, amount_usd_m numeric(18,4), line_text text, pl_line text, pl_amount_usd_m numeric(18,4)",
        gl_rows)
    # the income statement below EBITDA (owner, 19 Nov 2026: a Sankey of the statement down to net income):
    # depreciation and amortisation from each entity's asset base (about 3 % a year smaller per year back), finance
    # costs on its share of the group's debt, income tax on its profit before tax at the entity's effective rate.
    # Fixed per entity, no random draws (the story's stream stays put); EBITDA itself is untouched.
    below = []
    for e, (da, fin, rate) in {"up": (D("212"), D("21.5"), D("0.42")), "dn": (D("96"), D("9.2"), D("0.22")),
                               "mc": (D("58"), D("13.8"), D("0.15"))}.items():
        for mi, m in enumerate(closed):
            dam = q4(da * (1 - D("0.03") * (y - m.year)))
            pbt = story["E_act"][e][mi] - dam - fin
            below += [(e, m, "Depreciation and amortisation", -dam), (e, m, "Finance costs", -q4(fin)),
                      (e, m, "Income tax", -q4(max(pbt, D(0)) * rate))]
    add("erp_fin.below_ebitda", "entity_id text, fiscal_period date, pl_line text, amount_usd_m numeric(18,4)", below)
    pv = [("BUD-" + f"{(y - 2) % 100:02d}", f"Budget FY{(y - 2) % 100:02d} v3", "budget", y - 2, "locked", date(y - 3, 12, 12)),
          ("BUD-" + f"{(y - 1) % 100:02d}", f"Budget FY{(y - 1) % 100:02d} v3", "budget", y - 1, "locked", date(y - 2, 12, 11)),
          (f"BUD-{yy}", f"Budget FY{yy} v4", "budget", y, "locked", date(y - 1, 12, 14)),
          *[(f"LE-{k:02d}", f"Latest estimate LE-{k:02d}", "latest_estimate", y, "published", date(y, k + 1, 14))
            for k in range(1, 9)],
          ("LE-09", "Latest estimate LE-09", "latest_estimate", y, "published", date(y, 10, 14)),
          ("LE-10", "Latest estimate LE-10", "latest_estimate", y, "working", date(y, 11, 12))]
    add("erp_fin.plan_version", "version_id text, version_name text, version_type text, fiscal_year bigint, "
        "status text, status_date date", pv)
    plan_rows = []
    for vid, vname, vtype, fy, status, _d in pv:
        for mi, combos in enumerate(story["versions"][vid]):
            period = date(fy, mi + 1, 1)
            for (acc, cc), amt in sorted(combos.items()):
                plan_rows.append((vid, period, acc, cc, amt, vtype, status, ACC[acc][2], amt * ACC[acc][3]))
    add("erp_fin.plan_line", "version_id text, fiscal_period date, account_id text, cost_centre_id text, "
        "amount_usd_m numeric(18,4), version_type text, version_status text, pl_line text, "
        "pl_amount_usd_m numeric(18,4)", plan_rows)
    add("erp_fin.budget_code", "budget_code text, budget_code_name text, entity_id text, region_id text, "
        "spend_type text, fiscal_year bigint, approved_budget_usd_m bigint, budget_owner text",
        [(c[0], c[1], c[2], c[3], c[4], y, c[5], BUDGET_OWNER[c[0]]) for c in CODES])

    # proc ----------------------------------------------------------------------------------------------
    regions = [r[0] for r in REGIONS]
    add("proc.vendor", "vendor_id text, vendor_name text, region_id text",
        [(f"V-{i + 1:04d}", n, regions[i % 3]) for i, n in enumerate(VENDORS)])
    prefixes = {"PO": "Purchase order", "PR": "Purchase requisition", "RO": "Release order", "CO": "Contract"}
    open_by_prefix = {"PO": D("390.8"), "PR": D("277.4"), "RO": D("64.7"), "CO": D("43.2")}  # 776.1
    total_com = sum(c[7] for c in CODES)
    assert total_com == D("776.1"), total_com
    cells: dict[tuple[str, str], Decimal] = {}
    pfx = list(open_by_prefix)
    biggest = "AFE-UP-2240"
    for c in CODES:
        if c[0] == biggest:
            continue
        for p, part in zip(pfx, split_exact(c[7], [float(open_by_prefix[p]) for p in pfx], Q3)):
            cells[(c[0], p)] = part
    big = next(c for c in CODES if c[0] == biggest)
    for p in pfx:
        cells[(biggest, p)] = open_by_prefix[p] - sum(v for (k, pp), v in cells.items() if pp == p)
        assert cells[(biggest, p)] > 0
    assert sum(cells[(biggest, p)] for p in pfx) == big[7]
    docs, seq = [], {}

    def docno(p, yr):
        seq[(p, yr)] = seq.get((p, yr), 0) + 1
        return f"{p}-{yr % 100:02d}-{seq[(p, yr)]:05d}"

    for (code, p), amt in sorted(cells.items()):
        k = max(1, min(6, int(amt // 6) + 1))
        for part in split_exact(amt, [rng.uniform(.5, 1.5) for _ in range(k)], Q3):
            dd = date(y, rng.randint(3, 10), rng.randint(1, 28))
            docs.append([docno(p, y), p, prefixes[p], code, f"V-{rng.randint(1, 24):04d}", dd,
                         q3(part * D(repr(rng.uniform(1.2, 1.9)))), part, "open", False])
    codes = [c[0] for c in CODES]
    while len(docs) < 1475:  # closed documents: received and invoiced in full
        p = rng.choice(["PO", "PO", "PR", "RO", "CO"])
        yr = rng.choice([y - 2, y - 1, y])
        dd = date(yr, rng.randint(1, 10 if yr == y else 12), rng.randint(1, 28))
        docs.append([docno(p, yr), p, prefixes[p], rng.choice(codes), f"V-{rng.randint(1, 24):04d}", dd,
                     q3(rng.uniform(.05, 6)), D("0.000"), "closed", False])
    for src in (docs[3], docs[40], docs[77]):  # duplicates kept for audit, excluded from committed totals
        dup = list(src)
        dup[0] = docno(dup[1], y)
        dup[9] = True
        docs.append(dup)
    add("proc.commitment_document", "document_no text, document_prefix text, document_type text, budget_code text, "
        "vendor_id text, document_date date, document_value_usd_m numeric(18,3), open_value_usd_m numeric(18,3), "
        "document_status text, is_duplicate boolean", [tuple(d) for d in docs])

    # capex ---------------------------------------------------------------------------------------------
    afes = [c for c in CODES if c[4] == "Capex"]
    # a project runs over its own window, not the calendar year (owner, 19 Nov 2026): its cost starts in its first
    # month, and the plan spreads the approved budget evenly from the first to the last month of the project
    def window(c: tuple) -> tuple[date, date, int, int]:
        (sy, sm), (ey, em) = AFE_WINDOW[c[0]]
        first, last = date(y + sy, sm, 1), date(y + ey, em, 1)
        months = (last.year - first.year) * 12 + last.month - first.month + 1
        return first, last, months, max(0, (first.year - y) * 12 + first.month - 1)

    add("capex.afe", "afe_id text, afe_name text, entity_id text, region_id text, project_phase text, "
        "approved_budget_usd_m bigint, physical_progress_pct bigint, planned_start date, planned_end date",
        [(c[0], c[1], c[2], c[3], AFE_INFO[c[0]][0], c[5], AFE_INFO[c[0]][1], window(c)[0], window(c)[1])
         for c in afes])
    acm, capex_act = [], {e: [D(0)] * 10 for e in ("up", "dn", "mc")}
    for c in afes:
        first, _last, months, i0 = window(c)
        w = spread(c[6], 10, rng)  # the same draws as before; only the project's own months keep their share
        monthly = split_exact(c[6], [float(w[i]) for i in range(i0, 10)])
        cum = D(0)
        for k, amt in enumerate(monthly):
            i = i0 + k
            cum += amt
            capex_act[c[2]][i] += amt
            com = q3(c[7] * D(repr(.55 + .45 * k / max(1, 9 - i0)))) if i < 9 else c[7]
            acm.append((c[0], date(y, i + 1, 1), amt, cum, com, q3(D(c[5]) * D(k + 1) / months)))
    add("capex.afe_cost_monthly", "afe_id text, fiscal_period date, actual_usd_m numeric(18,4), "
        "actual_to_date_usd_m numeric(18,4), committed_usd_m numeric(18,3), planned_to_date_usd_m numeric(18,3)", acm)
    cm = []
    cap_budget = {e: D(sum(c[5] for c in afes if c[2] == e)) for e in ("up", "dn", "mc")}
    for e in ("up", "dn", "mc"):
        for yi, yr in enumerate((y - 2, y - 1, y)):
            bud = spread(cap_budget[e] * (D(".86") if yi == 0 else D(".93") if yi == 1 else D(1)), 12, None)
            act = spread(cap_budget[e] * (D(".82") if yi == 0 else D(".9")), 12, rng) if yi < 2 else capex_act[e]
            for m in range(12):
                a = act[m] if (yi < 2 or m < 10) else None
                cm.append((e, date(yr, m + 1, 1), bud[m], a, a if a is not None else bud[m]))
    add("capex.capex_monthly", "entity_id text, fiscal_period date, budget_usd_m numeric(18,4), "
        "actual_usd_m numeric(18,4), latest_estimate_usd_m numeric(18,4)", cm)
    add("capex.cost_move", "release_order_no text, from_afe_id text, to_afe_id text, amount_usd_m numeric(18,3), "
        "match_basis text, match_confidence numeric(5,2), entity_id text, moved_on date", [
            (f"RO-{yy}-0433", "AFE-MS-1102", "AFE-MS-1107", D("2.6"), "Exact release order", D("1.00"), "mc", date(y, 9, 18)),
            (None, "AFE-UP-2302", "AFE-UP-2240", D("0.7"), "Amount, vendor and date", D("0.64"), "up", date(y, 8, 4)),
            (None, "AFE-DS-3310", "AFE-DS-3318", D("1.9"), "Amount, vendor and date", D("0.81"), "dn", date(y, 9, 2)),
            (f"RO-{yy}-0388", "AFE-UP-2240", "AFE-UP-2291", D("1.4"), "Exact release order", D("1.00"), "up", date(y, 10, 9))])

    # ops -----------------------------------------------------------------------------------------------
    add("ops.asset", "asset_id text, asset_name text, entity_id text, region_id text, volume_unit text, asset_type text",
        ASSETS)
    total = []
    for i in range(34):
        total.append(round(405 + 22 * i / 33 + 3.2 * math.sin(i / 1.7) + rng.uniform(-1.5, 1.5), 2))
    total[5], total[33] = 401.26, 430.37
    total = [min(max(t, 401.5), 430.0) if i not in (5, 33) else t for i, t in enumerate(total)]
    prod = []
    fa_first = [134.21, 138.19, 136.49]
    upstream = []
    for i in range(34):
        t = total[i]
        if i == 33:
            fa, fb, fc = 147.15, 127.95, 91.07
        else:
            fa = fa_first[i] if i < 3 else round(t * .336 + rng.uniform(-1, 1), 2)
            fb = round(t * .318 + rng.uniform(-1, 1), 2)
            fc = round(t * .205 + rng.uniform(-.8, .8), 2)
        fd = round(t - fa - fb - fc, 2)
        upstream.append(D(repr(t)))
        plan = {"FLD-A": 135.8 if i < 12 else 141.0 if i < 24 else 146.0, "FLD-B": 135.0 if i < 24 else 140.0,
                "FLD-C": 88.0, "FLD-D": 62.0}
        for a, v in (("FLD-A", fa), ("FLD-B", fb), ("FLD-C", fc), ("FLD-D", fd)):
            prod.append((a, closed[i], D(repr(plan[a])), D(repr(v))))
        others = {"REF-CDU1": (180.0, 176 + rng.uniform(-3, 3)), "REF-FCC1": (65.0, 63.5 + rng.uniform(-1.5, 1.5)),
                  "RTL-N": (96.0, 94 + rng.uniform(-4, 4)), "RTL-C": (81.0, 80 + rng.uniform(-4, 4)),
                  "GP-1": (420.0, 414 + rng.uniform(-8, 8)), "PL-1": (300.0, 296 + rng.uniform(-6, 6))}
        if i == 33:
            others["REF-FCC1"] = (65.0, 58.2)
        for a, (p, v) in others.items():
            prod.append((a, closed[i], D(repr(p)), q3(v)))
    add("ops.production_monthly", "asset_id text, fiscal_period date, plan_volume numeric(18,3), "
        "actual_volume numeric(18,3)", prod)
    oct_ = date(y, 10, 1)
    ev = [("EV-001", "FLD-B", datetime(y, 10, 6, 4, 10), datetime(y, 10, 15, 2, 0),
           "Unplanned shut-in after the K-301 compressor trip; production resumed on day 10", D("41.5"), "bad"),
          ("EV-002", "REF-FCC1", datetime(y, 10, 19), datetime(y, 10, 25), "FCC-1 slowdown: six days at 60 % of rate",
           D("26"), "bad"),
          ("EV-003", "FLD-A", datetime(y, 9, 22), datetime(y, 9, 22), "Infill wells A-31 and A-32 online two weeks early",
           D("-6.5"), "good")]
    # what can happen at each kind of asset (a new well only at a field, a pump outage only at a retail site); every
    # list keeps the same tones in the same places, so the random draws, and with them the rest of the story, stay put
    tones = ("neutral", "neutral", "bad", "neutral", "neutral", "bad", "bad", "good")
    kinds = {t: list(zip(names, tones)) for t, names in {
        "field": ("Planned maintenance stop", "Well workover", "Power dip at the field", "Choke change after test",
                  "Flowline pigging run", "Late tanker lifting", "Water handling constraint", "New well tied in"),
        "refinery": ("Planned maintenance stop", "Catalyst change", "Power dip at the unit", "Feed switch after assay",
                     "Heat exchanger cleaning", "Late crude cargo", "Cooling water constraint", "Yield gain after tuning"),
        "retail": ("Site refurbishment", "Tank calibration", "Card payment outage", "Price board change",
                   "Delivery schedule change", "Late fuel delivery", "Pump outage", "New site opened"),
        "gas_plant": ("Planned maintenance stop", "Compressor wash", "Power dip at the plant", "Inlet choke change",
                      "Slug catcher pigging", "Late condensate lifting", "Water handling constraint", "Debottleneck online"),
        "pipeline": ("Planned maintenance stop", "Valve inspection", "Power dip at a pump station", "Meter proving",
                     "Pipeline pigging run", "Late tanker lifting", "Pressure restriction", "Drag reducer injection"),
    }.items()}
    for k in range(19):
        a = rng.choice(ASSETS)
        start = datetime(y - 2 + k // 8, rng.randint(1, 12), rng.randint(1, 26), rng.randint(0, 23))
        if start.date() >= oct_:
            start = start.replace(year=y - 1)
        desc, tone = rng.choice(kinds[a[5]])
        hrs = rng.randint(0, 96) if tone != "good" else 0
        lost = q3(rng.uniform(.4, 9) * (-1 if tone == "good" else 1))
        ev.append((f"EV-{k + 4:03d}", a[0], start, start + timedelta(hours=hrs), desc, lost, tone))
    add("ops.operating_event", "event_id text, asset_id text, started_at timestamp, ended_at timestamp, "
        "event_description text, lost_volume numeric(18,3), event_tone text", ev)

    # daily_feed ------------------------------------------------------------------------------------------
    wells = ([(f"A-{i}", "FLD-A") for i in range(11, 15)] + [(f"B-{i}", "FLD-B") for i in range(11, 15)] +
             [("C-21", "FLD-C"), ("C-22", "FLD-C"), ("D-31", "FLD-D"), ("D-32", "FLD-D")])
    end = date(y, 10, 31)
    days = [end - timedelta(days=i) for i in range(181, -1, -1)]  # 182 days
    loaded = datetime(y, 11, 1, 5, 40, tzinfo=TZ)
    wp = []
    for d in days:
        for w, a in wells:
            shut = a == "FLD-B" and date(y, 10, 6) <= d <= date(y, 10, 14)
            hrs = D(0) if shut else D(repr(round(rng.uniform(22.5, 24), 2)))
            oil = D(0) if shut else q3(rng.uniform(18, 34) * 1000 * (1 if a in ("FLD-A", "FLD-B") else .6))
            wp.append((d, w, a, oil, q3(float(oil) * rng.uniform(.9, 1.4)), hrs,
                       "unplanned shut-in" if shut else "producing", "corvane_ops_historian", f"batch-{d:%Y%m%d}", loaded))
    add("daily_feed.well_production_daily", "prod_date date, well_id text, asset_id text, oil_bbl numeric(18,3), "
        "gas_mscf numeric(18,3), operating_hours numeric(6,2), well_status text, source_database text, batch_id text, "
        "loaded_at timestamptz", wp)
    up_days = days[-91:]
    ut = []
    for d in up_days:
        for a in ("REF-CDU1", "REF-FCC1", "GP-1"):
            slow = a == "REF-FCC1" and date(y, 10, 19) <= d <= date(y, 10, 24)
            pct = D("60.0") if slow else q3(rng.uniform(94, 100))
            ut.append((d, a, q3(float(pct) * .24), pct, "corvane_ops_historian", f"batch-{d:%Y%m%d}", loaded))
    add("daily_feed.uptime_daily", "business_date date, asset_id text, available_hours numeric(6,3), "
        "uptime_pct numeric(6,3), source_database text, batch_id text, loaded_at timestamptz", ut)
    fl = []
    for d in days:
        r = q3(rng.uniform(60, 110))
        nr = q3(rng.uniform(0, 40) + (220 if date(y, 10, 6) <= d <= date(y, 10, 8) else 0))
        fl.append((d, "GP-1", r + nr, r, nr, "compressor constraint" if nr > 150 else "routine operations",
                   "corvane_ops_historian", f"batch-{d:%Y%m%d}", loaded))
    add("daily_feed.flaring_daily", "flare_date date, facility_id text, total_flared_mscf numeric(18,3), "
        "routine_flared_mscf numeric(18,3), non_routine_flared_mscf numeric(18,3), flare_reason text, "
        "source_database text, batch_id text, loaded_at timestamptz", fl)

    # mkt -------------------------------------------------------------------------------------------------
    def path(first: list[float], lo: tuple[int, float], hi: tuple[int, float], last: float, wob: float):
        pts = {0: first[0], lo[0]: lo[1], hi[0]: hi[1], 33: last}
        keys = sorted(pts)
        out = []
        for i in range(34):
            if i < len(first):
                out.append(first[i])
                continue
            if i in pts:
                out.append(pts[i])
                continue
            a = max(k for k in keys if k < i)
            b = min(k for k in keys if k > i)
            v = pts[a] + (pts[b] - pts[a]) * (i - a) / (b - a) + rng.uniform(-wob, wob)
            out.append(min(max(v, lo[1] + .01), hi[1] - .01))
        return out

    brent = path([75.02, 78.69, 76.82], (15, 63.9), (32, 84.49), 83.8, 2.0)
    crack = path([9.28, 9.97, 9.17], (30, 6.87), (4, 10.05), 7.2, .35)
    gas = path([3.25, 3.29, 3.27], (19, 2.53), (8, 3.44), 2.74, .12)
    deck = [75.0] * 12 + [72.0] * 12 + [78.0] * 10
    mp = [(closed[i], q3(brent[i]), D(repr(deck[i])), q3(crack[i]), D(repr(8.5 if i < 12 else 8.0 if i < 24 else 7.5)),
           q3(gas[i]), D(repr(3.0 if i < 12 else 2.9 if i < 24 else 2.8))) for i in range(34)]
    add("mkt.market_price_monthly", "price_month date, brent_usd_bbl numeric(10,3), price_deck_brent_usd_bbl "
        "numeric(10,3), crack_321_usd_bbl numeric(10,3), plan_crack_321_usd_bbl numeric(10,3), gas_price_usd_mmbtu "
        "numeric(10,3), plan_gas_price_usd_mmbtu numeric(10,3)", mp)
    infl = [100.23 + (109.27 - 100.23) * (i / 33) ** 1.1 for i in range(34)]
    ci = [(closed[i], q3(infl[i]), q3(100 + .22 * i), q3(100 + 4 * math.sin(i / 5) + i * .15 + rng.uniform(-1, 1)),
           q3(100 - 3 + 6 * math.sin(i / 7) + rng.uniform(-1, 1))) for i in range(34)]
    add("mkt.cost_index_monthly", "index_month date, cost_inflation_index numeric(10,3), plan_cost_inflation_index "
        "numeric(10,3), rig_services_index numeric(10,3), steel_index numeric(10,3)", ci)
    eur = path([0.9215, 0.9254], (9, 0.8916), (28, 0.9605), 0.9458, .006)
    fx = []
    for i in range(34):
        fx.append((closed[i], "USD/EUR", D(repr((.92, .91, .93)[i // 12])), D(f"{eur[i]:.4f}")))
        fx.append((closed[i], "USD/GBP", D(repr((.79, .78, .80)[i // 12])), D(f"{.79 + .02 * math.sin(i / 4):.4f}")))
    add("mkt.fx_rate_monthly", "rate_month date, currency_pair text, budget_rate numeric(10,4), "
        "actual_average_rate numeric(10,4)", fx)

    # hr ----------------------------------------------------------------------------------------------------
    hc = []
    base_fte = {c[0]: rng.randint(40, 420) for c in CCS}
    for i in range(34):
        for c in CCS:
            fte = q3(base_fte[c[0]] * (1 + .002 * i) + rng.uniform(-3, 3))
            hc.append((c[0], closed[i], fte, q4(float(fte) * rng.uniform(.0105, .0125))))
    add("hr.headcount_monthly", "cost_centre_id text, headcount_month date, fte numeric(10,3), payroll_usd_m "
        "numeric(18,4)", hc)

    # fpa_store -----------------------------------------------------------------------------------------------
    P = {k: v[0] for k, v in PEOPLE.items()}
    add("fpa_store.budget_change_request", "request_id text, request_type text, entity_id text, amount_usd_m "
        "numeric(18,3), from_line text, to_line text, approval_route text, request_status text, submitted_on date", [
            ("CT-2291", "Contingency", "up", D("18.0"), "Upstream contingency pool", "AFE-UP-2291 Field B well intervention",
             "CFO (> 10 M)", "Pending", date(y, 10, 28)),
            ("CT-0314", "Contingency", "dn", D("6.0"), "Downstream contingency pool", "DS-FCC FCC spare pumps",
             "FP&A Manager (5–10 M)", "Pending", date(y, 11, 3)),
            ("TR-1051", "Transfer", "dn", D("2.2"), "DS-RTC Retail Coastal", "DS-RTN Retail North",
             "BU Head (≤ 5 M)", "Pending", date(y, 11, 5)),
            ("RV-0207", "Revision", "dn", D("12.0"), "", "DS-CDU CDU-1 operations", "CFO (> 10 M)", "Pending",
             date(y, 11, 6)),
            ("TR-1060", "Transfer", "mc", D("3.0"), "CO-IT Corporate IT", "MS-GP Gas plant operations",
             "BU Head (≤ 5 M)", "Returned", date(y, 10, 21)),
            ("TR-1042", "Transfer", "up", D("4.5"), "UP-EXP Exploration and appraisal", "UP-JVC Field C operations",
             "BU Head (≤ 5 M)", "Approved", date(y, 9, 15))])
    add("fpa_store.contingency_pool", "entity_id text, approved_usd_m numeric(18,3), used_usd_m numeric(18,3), "
        "pending_usd_m numeric(18,3), minimum_reserve_usd_m numeric(18,3)", [
            ("up", D("120"), D("60"), D("18"), D("30")), ("dn", D("45"), D("16"), D("6"), D("10")),
            ("mc", D("25"), D("8"), D("0"), D("5"))])
    add("fpa_store.doa_rule", "rule_id text, change_type text, band text, min_usd_m numeric(10,1), "
        "max_usd_m numeric(10,1), approver_role text", [
            ("DOA-1", "Transfer", "≤ 5 M", D(0), D(5), "BU Head"),
            ("DOA-2", "Transfer", "5–10 M", D(5), D(10), "FP&A Manager"),
            ("DOA-3", "Transfer", "> 10 M", D(10), None, "CFO"),
            ("DOA-4", "Contingency", "5–10 M", D(0), D(10), "FP&A Manager"),
            ("DOA-5", "Contingency", "> 10 M", D(10), None, "CFO"),
            ("DOA-6", "Revision", "5–10 M", D(0), D(10), "FP&A Manager"),
            ("DOA-7", "Revision", "> 10 M", D(10), None, "CFO")])
    # the anomaly agent's earlier flags, settled by a person in the year (no random draws: the story's stream stays put).
    # A resolved flag says whether its suggested fix was accepted or overridden, by whom and, for an override, why:
    # the Data & Configuration dashboard reads its AI acceptance rate from these rows
    settled = [  # entity, what was flagged, USD m, risk, suggested fix, accepted?, settled by, reason, month
        ("up", "Field A chemicals invoice coded to Field B", "1.2", ".74", "Recode to UP-FA-OP", True, "controller", "", 2),
        ("dn", "CDU-1 maintenance accrual booked twice", "2.4", ".86", "Reverse the second accrual", True, "controller", "", 2),
        ("mc", "Pipeline tariff income at the old rate", "0.8", ".55", "Rebill at the new tariff", False, "fpa_mgr",
         "The new tariff starts in April; the old rate is right for Q1", 3),
        ("up", "Partner cash call posted to opex", "3.1", ".81", "Reclass to the JV receivable", True, "controller", "", 3),
        ("dn", "Retail card fees in the fuel margin account", "0.4", ".49", "Move to 690100 selling costs", True,
         "budget_owner", "", 4),
        ("mc", "Possible duplicate payroll accrual", "1.6", ".78", "Reverse the duplicate accrual", True, "controller", "", 4),
        ("up", "Well test costs capitalised", "0.9", ".62", "Expense to 620100", False, "bu_head",
         "Appraisal well: capitalised under the AFE, as the accounting policy allows", 5),
        ("dn", "FCC catalyst stock booked as expense", "1.9", ".71", "Move to inventory", True, "controller", "", 5),
        ("mc", "Corporate travel charged to the gas plant", "0.3", ".58", "Recode to 690200", True, "controller", "", 6),
        ("up", "Field D tariff accrued twice in June", "1.1", ".83", "Reverse the duplicate accrual", True, "controller", "", 6),
        ("dn", "Rebate income with no matching contract", "0.7", ".66", "Hold; ask Procurement for the contract", True,
         "budget_owner", "", 7),
        ("mc", "IT cloud spend in the capex AFE", "0.6", ".61", "Expense to 690300", False, "fpa_mgr",
         "Implementation phase of the planning system: capitalised as approved", 7),
        ("up", "Field B lifting cost outside the cost centre", "2.2", ".79", "Recode to UP-FB-OP", True, "controller", "", 8),
        ("dn", "Tank farm upgrade invoice booked to opex", "1.4", ".72", "Move to AFE-DS-3318", True, "controller", "", 8),
        ("mc", "Export terminal demurrage not accrued", "0.5", ".57", "Accrue the demurrage claim", False, "controller",
         "The claim is disputed with the shipowner; no accrual until it is agreed", 9),
        ("up", "Rig services invoice posted twice", "1.8", ".88", "Cancel the duplicate", True, "controller", "", 9),
        ("dn", "Turnaround spend coded to CDU-1 operations", "2.6", ".76", "Move to AFE-DS-3310", True, "controller", "", 9),
    ]
    flags = [(f"AN-{i + 9:02d}", e, what, D(usd), D(risk), fix, "Resolved", "Suggestion accepted" if ok else "Overridden",
              PEOPLE[who][0], why or None, date(y, m, 12 + i % 9)) for i, (e, what, usd, risk, fix, ok, who, why, m) in enumerate(settled)]
    add("fpa_store.flagged_posting", "flag_id text, entity_id text, flag_description text, amount_usd_m "
        "numeric(18,3), risk_score numeric(4,2), suggested_action text, flag_status text, resolution text, "
        "resolved_by text, resolution_reason text, resolved_on date", [r + (("Suggestion accepted", PEOPLE["controller"][0], None, date(y, 10, 28)) if r[6] == "Resolved" else (None,) * 4)
        for r in [
            ("AN-08", "up", "Field C partner billing Q2 true-up posted twice (break 3.2 above the 1.0 tolerance)",
             D("3.2"), D(".88"), "Request credit note; reverse accrual", "Open"),
            ("AN-01", "dn", "Consultancy fees booked to the CDU-1 turnaround cost centre", D("4.5"), D(".82"),
             "Recode to 690200 corporate services", "Open"),
            ("AN-02", "mc", "Possible duplicate vendor invoice (Halvard Pump Services)", D("0.6"), D(".77"),
             "Hold payment; check invoice", "Open"),
            ("AN-03", "up", "Well services accrual not reversed after invoice", D("2.1"), D(".71"),
             "Reverse the September accrual", "Open"),
            ("AN-04", "dn", "Retail fuel rebate posted to the wrong cost centre", D("1.8"), D(".64"),
             "Move to DS-RTC", "Open"),
            ("AN-05", "mc", "IT licence capitalised below the capitalisation threshold", D("1.7"), D(".58"),
             "Expense to 690300", "Open"),
            ("AN-06", "up", "Field D transport tariff at last year's rate", D("1.4"), D(".52"),
             "Confirm the new tariff with the operator", "Open"),
            ("AN-07", "dn", "Catalyst purchase posted twice in the PO interface", D("0.9"), D(".69"),
             "Cancelled duplicate", "Resolved")]] + flags)
    # the October variance by entity and P&L line, actual minus Budget FY26, from the rows written above: the commentary
    # explains it driver by driver and adds up to it exactly (review, 19 Nov 2026: the drivers summed to -103 beside a
    # revenue variance of +79). The last driver of each entity and line takes what the named ones leave.
    def oct_by_line(rows: list[tuple], period: int, cc: int, version: str | None = None) -> dict[tuple[str, str], Decimal]:
        """October's signed P&L amount per (entity, P&L line); `period` and `cc` are the rows' column positions."""
        out: dict[tuple[str, str], Decimal] = {}
        for r in rows:
            if r[period] == oct_ and (version is None or r[0] == version):
                key = (CC_ENTITY[r[cc]], r[-2])
                out[key] = out.get(key, D(0)) + r[-1]
        return out

    act = oct_by_line(gl_rows, period=2, cc=4)
    bud = oct_by_line(plan_rows, period=1, cc=3, version=f"BUD-{yy}")
    var = {k: act.get(k, D(0)) - bud.get(k, D(0)) for k in set(act) | set(bud)}
    drivers = [  # entity, P&L line, driver, amount (None: the rest of the line), risk, owner, status, text
        ("up", "Revenue", "Field B volume (shutdown)", D("-110"), ".91", "bu_head", "Owner input", ""),
        ("up", "Revenue", "Upstream realised price above deck", None, ".35", "analyst", "Accepted",
         "Realised prices above the locked price deck."),
        ("up", "Operating cost", "Lifting cost (well intervention)", D("-25"), ".55", "bu_head", "Accepted",
         "Well intervention on Field B (AFE-UP-2291)."),
        ("up", "Operating cost", "Maintenance timing, Fields A and D", None, ".40", "bu_head", "Accepted",
         "Planned maintenance brought forward from November."),
        ("dn", "Revenue", "Refining & Marketing crack spread below plan", D("-26"), ".62", "budget_owner", "Accepted",
         "The 3-2-1 crack stayed below the plan spread for the month."),
        ("dn", "Revenue", "FCC-1 slowdown", D("-18"), ".66", "budget_owner", "Draft", "Draft: six days at 60 % of rate."),
        ("dn", "Revenue", "Retail margin", D("-34"), ".57", "budget_owner", "In review",
         "Lower retail margin in the North cluster."),
        ("dn", "Revenue", "Refined product volumes above plan", None, ".30", "budget_owner", "Accepted",
         "CDU-1 ran above plan after the FCC-1 slowdown ended."),
        ("dn", "Operating cost", "Refinery utilities and energy cost", None, ".45", "budget_owner", "Accepted",
         "Higher gas and power prices at the refinery."),
        ("mc", "Revenue", "Pipeline tariff income", D("5"), ".2", "controller", "Accepted",
         "Higher throughput on the export pipeline."),
        ("mc", "Revenue", "Gas processing fees below plan", None, ".35", "controller", "Accepted",
         "Lower third-party gas through the Wadi Sel plant."),
        ("mc", "G&A", "Corporate IT spend", D("-12"), ".48", "controller", "Draft", "Draft: licence renewals."),
        ("mc", "G&A", "Corporate services savings", None, ".25", "controller", "Accepted",
         "Vacancies and lower advisory fees offset the IT renewals."),
    ]
    named: dict[tuple[str, str], Decimal] = {}
    for e, line, _d, amt, *_ in drivers:
        if amt is not None:
            named[(e, line)] = named.get((e, line), D(0)) + amt
    commentary = []
    for i, (e, line, driver, amt, risk, who, status, text) in enumerate(drivers, 1):
        amount = amt if amt is not None else q3(var.get((e, line), D(0)) - named.get((e, line), D(0)))
        if status == "Accepted" and amt is None:
            text = f"{text} {'Added' if amount >= 0 else 'Cost'} {abs(amount):,.1f}."
        commentary.append((i, e, driver, line, amount, D(risk), P[who], status, text, oct_))
    add("fpa_store.variance_commentary", "variance_no bigint, entity_id text, variance_line text, pl_line text, "
        "amount_usd_m numeric(18,3), risk_score numeric(4,2), owner_name text, commentary_status text, "
        "commentary_text text, fiscal_period date", commentary)
    tasks = []
    today = max(date(y, 11, 17), loads_until or date(y, 11, 17))  # the day the process board is read
    cycles = [  # project, workflow, name, steps (id, label, role), done, blocked step index, start
        (f"PRJ-{yy}-W1", "W1", f"FY{(y + 1) % 100:02d} targets & price deck", ["1.1", "1.2", "1.3", "1.4"],
         ["FP&A Manager", "CFO", "FP&A Manager", "CFO"], 4, None, date(y, 9, 1)),
        (f"PRJ-{yy}-W3", "W3", "Oct interval close", ["3.1", "3.2", "3.3", "3.4", "3.5"],
         ["Financial Controller"] * 5, 3, 3, date(y, 11, 1)),
        (f"PRJ-{yy}-W4", "W4", "Oct variance & commentary", ["4.1", "4.2", "4.3", "4.4", "4.5"],
         ["FP&A Analyst", "FP&A Analyst", "Budget Owner", "Budget Owner", "FP&A Manager"], 3, 3, date(y, 11, 3)),
        (f"PRJ-{yy}-W8", "W8", "AFE supplement, Field B well intervention", ["8.1", "8.2", "8.3", "8.4"],
         ["Budget Owner", "FP&A Analyst", "FP&A Manager", "CFO"], 3, 3, date(y, 10, 28)),
        (f"PRJ-{yy}-W5", "W5", "Latest estimate LE-10", ["5.1", "5.2", "5.3", "5.4", "5.5", "5.6"],
         ["FP&A Analyst", "FP&A Analyst", "Budget Owner", "FP&A Manager", "FP&A Analyst", "CFO"], 4, None,
         date(y, 11, 4)),
        (f"PRJ-{yy}-W7", "W7", "Oct management pack", ["7.1", "7.2", "7.3", "7.4", "7.5"],
         ["FP&A Analyst", "FP&A Analyst", "FP&A Manager", "FP&A Manager", "CFO"], 0, None, date(y, 11, 10)),
        (f"PRJ-{yy}-W6", "W6", "Low-price case, capex deferral", ["6.1", "6.2", "6.3", "6.4"],
         ["FP&A Manager", "FP&A Analyst", "FP&A Manager", "CFO"], 2, 2, date(y, 11, 6)),
        (f"PRJ-{yy}-W2", "W2", f"FY{(y + 1) % 100:02d} annual budget", ["2.1", "2.2", "2.3", "2.4", "2.5", "2.6", "2.7"],
         ["FP&A Manager", "FP&A Manager", "Budget Owner", "Budget Owner", "FP&A Manager", "CFO", "CFO"], 2, None,
         date(y, 10, 20)),
    ]
    blockers = {"3.4": "Field C partner billing break 3.2 above the 1.0 tolerance",
                "4.4": "Commentary on the Field B volume variance not received",
                "8.4": "Waiting for the CFO: amount above 10 M", "6.3": "Driver set not agreed"}
    for pid, wf, name, steps, roles, done, blocked, start in cycles:
        for i, (sid, role) in enumerate(zip(steps, roles)):
            s = start + timedelta(days=2 * i)
            due = s + timedelta(days=3)
            if i < done:
                status, st, comp = "Completed", s, s + timedelta(days=2)
            elif blocked is not None and i == blocked:
                status, st, comp = "Blocked", s, None
            elif i == done:
                status, st, comp = "In progress", s, None
            else:
                # a step that has not started is planned after the one in hand: three days per step from today, not
                # from the cycle's first day (review, 19 Nov 2026: 17 of 19 open steps read as overdue)
                status, st, comp = "Not started", None, None
                due = max(due, today + timedelta(days=3 * (i - done)))
            tasks.append((pid, wf, name, sid, role, status, st, comp, due, blockers.get(sid) if status == "Blocked" else None))
    assert len(tasks) == 40 and sum(t[5] != "Completed" for t in tasks) == 19
    add("fpa_store.process_task", "project_id text, workflow_id text, project_name text, step_id text, owner_role text, "
        "task_status text, started_on date, completed_on date, due_on date, blocker text", tasks)
    sources = [("Production historian", 210000), ("ERP (finance)", 980000), ("HR system", 42000),
               ("Market data", 3500), ("Procurement", 320000), ("Project / capex system", 61000)]
    loads, n = [], 0
    # the daily loads keep running after the close: up to the day the warehouse is generated (--loads-until), never
    # before 13 November of the close year
    load_end = max(date(y, 11, 13), loads_until or date(y, 11, 13))
    for back in range((load_end - date(y, 10, 14)).days, -1, -1):
        d = load_end - timedelta(days=back)
        for src, base in sources:
            n += 1
            failed = src == "Production historian" and back == 11
            loads.append((f"LD-{n:05d}", src, datetime(d.year, d.month, d.day, 5, 40, tzinfo=TZ),
                          "Failed" if failed else "Succeeded", 0 if failed else int(base * rng.uniform(.85, 1.15)),
                          "Timeout reading the historian archive" if failed else None))
    add("fpa_store.data_load", "load_id text, source_system text, started_at timestamptz, load_status text, "
        "records_loaded bigint, error_message text", loads)
    add("fpa_store.mapping_rule", "rule_id text, source_system text, rule_name text, mapped_records bigint, "
        "unmapped_records bigint, rule_status text", [
            ("MR-1", "HR system", "Position to cost centre", 4120, 12, "Active"),
            ("MR-2", "Procurement", "Vendor to vendor master", 1475, 3, "Active"),
            ("MR-3", "ERP (finance)", "GL account to planning account", 13996, 1, "Active"),
            ("MR-4", "ERP (finance)", "Cost centre to entity and region", 13997, 0, "Active"),
            ("MR-5", "Project / capex system", "WBS to AFE", 70, 0, "Active"),
            ("MR-6", "Production historian", "Tag to asset", 340, 0, "Active")])
    series = [("Group EBITDA", None, "ebitda", "fpa_series.group_ebitda_monthly", "ebitda_usd_m", "USD m"),
              ("Upstream EBITDA", "up", "ebitda", "fpa_series.ebitda_up_monthly", "ebitda_usd_m", "USD m"),
              ("Refining & Marketing EBITDA", "dn", "ebitda", "fpa_series.ebitda_dn_monthly", "ebitda_usd_m", "USD m"),
              ("Midstream & Corporate EBITDA", "mc", "ebitda", "fpa_series.ebitda_mc_monthly", "ebitda_usd_m", "USD m"),
              ("Group revenue", None, "revenue", "fpa_series.group_revenue_monthly", "revenue_usd_m", "USD m"),
              ("Upstream production", "up", "production", "fpa_series.upstream_production_monthly",
               "production_kboe_d", "kboe/d"),
              ("Operating costs", None, "opex", "fpa_series.group_opex_monthly", "opex_usd_m", "USD m"),
              ("Operating cash flow", None, "ocf", "fpa_series.operating_cash_flow_monthly", "ocf_usd_m", "USD m"),
              # more forecasts (owner, 20 Nov 2026): the bottom line, the spending and the cash, and two volumes
              ("Group net income", None, "net_income", "fpa_series.net_income_monthly", "net_income_usd_m", "USD m"),
              ("Capital expenditure", None, "capex", "fpa_series.capex_group_monthly", "capex_usd_m", "USD m"),
              ("Free cash flow", None, "fcf", "fpa_series.free_cash_flow_monthly", "fcf_usd_m", "USD m"),
              ("Refinery throughput", "dn", "throughput", "fpa_series.refinery_throughput_monthly",
               "throughput_kbbl_d", "kbbl/d"),
              ("Gas plant throughput", "mc", "throughput", "fpa_series.midstream_throughput_monthly",
               "throughput_mmscf_d", "MMscfd"),
              # forecasts for every operational KPI (owner, 26 Nov 2026: "ik wil voor alles forecasts"): the prices,
              # uptime, flaring and the cost of sales the inventory estimate is derived from
              ("Brent", None, "price", "fpa_series.market_driver_monthly", "brent_usd_bbl", "USD/bbl"),
              ("3-2-1 crack", None, "price", "fpa_series.market_driver_monthly", "crack_321_usd_bbl", "USD/bbl"),
              ("Uptime", "dn", "uptime", "fpa_series.uptime_monthly", "uptime_pct", "%"),
              ("Flaring", "mc", "flaring", "fpa_series.flaring_monthly", "flared_mmscf", "MMscf"),
              ("Cost of sales", None, "cost_of_sales", "fpa_series.cost_of_sales_monthly", "cost_of_sales_usd_m",
               "USD m")]
    add("fpa_store.forecast_series", "prediction text, entity_id text, measure text, series_table text, "
        "value_column text, unit text, date_column text", [s + ("period_month",) for s in series])
    # the forecasts read the market drivers from fpa_series, which reaches back as far as the series they explain
    MP = CI = ("fpa_series.market_driver_monthly", "period_month")
    drv = {
        "Brent": (*MP, "brent_usd_bbl"), "Crack spread": (*MP, "crack_321_usd_bbl"),
        "Gas price": (*MP, "gas_price_usd_mmbtu"), "Cost inflation": (*CI, "cost_inflation_index"),
        "Rig services index": (*CI, "rig_services_index"), "Steel index": (*CI, "steel_index"),
        "Upstream production": ("fpa_series.upstream_production_monthly", "period_month", "production_kboe_d"),
        "USD/EUR": ("fpa_series.usd_eur_monthly", "period_month", "usd_eur"),
        "Midstream throughput": ("fpa_series.midstream_throughput_monthly", "period_month", "throughput_mmscf_d"),
        "Refinery throughput": ("fpa_series.refinery_throughput_monthly", "period_month", "throughput_kbbl_d"),
        "Uptime": ("fpa_series.uptime_monthly", "period_month", "uptime_pct"),
    }
    links = {"Group EBITDA": ["Brent", "Cost inflation", "Crack spread", "Gas price", "Upstream production", "USD/EUR"],
             "Group revenue": ["Brent", "Crack spread", "Gas price", "Upstream production"],
             "Midstream & Corporate EBITDA": ["Cost inflation", "Gas price", "Midstream throughput", "USD/EUR"],
             "Refining & Marketing EBITDA": ["Brent", "Cost inflation", "Crack spread", "Refinery throughput"],
             "Upstream EBITDA": ["Brent", "Cost inflation", "Gas price", "Rig services index", "Steel index",
                                 "Upstream production"],
             "Upstream production": ["Brent"],
             "Group net income": ["Brent", "Cost inflation", "Crack spread", "Gas price", "Upstream production"],
             "Capital expenditure": ["Brent", "Rig services index", "Steel index"],
             "Free cash flow": ["Brent", "Gas price", "Steel index", "Upstream production"],
             "Refinery throughput": ["Crack spread", "Uptime"],
             "Gas plant throughput": ["Gas price", "Uptime"],
             # the drivers of the operational forecasts (owner, 26 Nov 2026: "retrain with drivers")
             "Brent": ["Gas price", "USD/EUR", "Cost inflation"],
             "3-2-1 crack": ["Brent", "Gas price"],
             "Flaring": ["Midstream throughput", "Uptime"],
             "Cost of sales": ["Brent", "Crack spread", "Refinery throughput"]}
    add("fpa_store.forecast_driver", "prediction text, driver_label text, driver_table text, date_column text, "
        "value_column text, aggregation text",
        [(p, d, *drv[d], "avg") for p, ds in links.items() for d in ds])
    add("fpa_store.dataset_version", "dataset_version_id text, prediction text, created_at timestamptz, "
        "months bigint, first_month date, last_month date, quality_gate text",
        [(f"DSV-{y}-08", "Group EBITDA", datetime(y, 9, 1, 8, 0, tzinfo=TZ), 32, closed[0], date(y, 8, 1), "passed")])

    # fpa_series: derived from the general ledger and the operational tables ------------------------------------
    def gl_sum(mi, pred):
        return sum(amt * ACC[acc][3] for (acc, cc), amt in story["actual"][mi].items() if pred(acc, cc))

    def ent(e):
        return lambda acc, cc: CC_ENTITY[cc] == e

    below_by_month: dict[date, Decimal] = {}
    for _e, m, _line, amt in below:
        below_by_month[m] = below_by_month.get(m, D(0)) + amt
    capex_by_month = [sum((r[3] for r in cm if r[1] == closed[i] and r[3] is not None), D(0)) for i in range(34)]

    fs = {
        "group_ebitda_monthly": ("ebitda_usd_m", [gl_sum(i, lambda a, c: True) for i in range(34)]),
        "ebitda_up_monthly": ("ebitda_usd_m", [gl_sum(i, ent("up")) for i in range(34)]),
        "ebitda_dn_monthly": ("ebitda_usd_m", [gl_sum(i, ent("dn")) for i in range(34)]),
        "ebitda_mc_monthly": ("ebitda_usd_m", [gl_sum(i, ent("mc")) for i in range(34)]),
        "group_revenue_monthly": ("revenue_usd_m", [gl_sum(i, lambda a, c: ACC[a][2] == "Revenue") for i in range(34)]),
        "operating_cash_flow_monthly": ("ocf_usd_m", ocf_series(
            [gl_sum(i, lambda a, c: True) for i in range(34)],
            [gl_sum(i, lambda a, c: ACC[a][2] == "Revenue") for i in range(34)],
            [gl_sum(i, lambda a, c: ACC[a][2] == "Cost of sales") for i in range(34)],
            [gl_sum(i, lambda a, c: ACC[a][2] in ("Operating cost", "G&A")) for i in range(34)])),
        "group_opex_monthly": ("opex_usd_m", [-gl_sum(i, lambda a, c: ACC[a][2] in ("Operating cost", "G&A"))
                                              for i in range(34)]),
        "upstream_production_monthly": ("production_kboe_d", upstream),
        "refinery_throughput_monthly": ("throughput_kbbl_d", [r[3] for r in prod if r[0] == "REF-CDU1"]),
        "midstream_throughput_monthly": ("throughput_mmscf_d", [r[3] for r in prod if r[0] == "GP-1"]),
        "brent_monthly": ("brent_usd_bbl", [r[1] for r in mp]),
        # net income: EBITDA less the month's depreciation, finance costs and tax (erp_fin.below_ebitda)
        "net_income_monthly": ("net_income_usd_m", [gl_sum(i, lambda a, c: True) + below_by_month[closed[i]]
                                                    for i in range(34)]),
        "capex_group_monthly": ("capex_usd_m", capex_by_month),
        "usd_eur_monthly": ("usd_eur", [r[3] for r in fx if r[1] == "USD/EUR"]),
    }
    fs["free_cash_flow_monthly"] = ("fcf_usd_m", [o - c for o, c in zip(fs["operating_cash_flow_monthly"][1],
                                                                       capex_by_month)])
    fs["cost_of_sales_monthly"] = ("cost_of_sales_usd_m", [-gl_sum(i, lambda a, c: ACC[a][2] == "Cost of sales")
                                                           for i in range(34)])
    # uptime and flaring per month: the daily feed's month where it reaches (as the dashboards read it), before that
    # the operations archive — deterministic, no random draws, so every other table keeps its numbers
    ut_by: dict[date, list[float]] = {}
    for r in ut:
        ut_by.setdefault(r[0].replace(day=1), []).append(float(r[3]))
    fl_by: dict[date, float] = {}
    for r in fl:
        fl_by[r[0].replace(day=1)] = fl_by.get(r[0].replace(day=1), 0.0) + float(r[2]) / 1000.0
    all_months = [date(y - 4 + k // 12, k % 12 + 1, 1) for k in range(LEGACY_MONTHS)] + list(closed)

    def archive_uptime(k: int, m: date) -> float:
        return 97.0 + 1.1 * math.sin(1.3 * k) + 0.6 * math.cos(0.7 * k) - (1.4 if m.month in (7, 8) else 0.0)

    def archive_flaring(k: int, m: date) -> float:
        days_in = (month_end(m) - m).days + 1
        return days_in * 0.105 * (1 + 0.12 * math.sin(1.1 * k)) * 0.97 ** ((k - len(all_months)) / -12)

    ops_series = {
        "uptime_monthly": ("uptime_pct", [q3(sum(ut_by[m]) / len(ut_by[m])) if m in ut_by else q3(archive_uptime(k, m))
                                          for k, m in enumerate(all_months)]),
        "flaring_monthly": ("flared_mmscf", [q3(fl_by[m]) if m in fl_by else q3(archive_flaring(k, m))
                                             for k, m in enumerate(all_months)]),
    }
    # The predictions' series reach further back than the ERP (live from January two years ago): the months before it
    # come from the legacy management-reporting archive, so a forecast can be trained on the earlier years, tested on
    # the last year and asked for the next (owner, 19 Nov 2026). Same season and growth as the ledger's history.
    legacy_months = [date(y - 4 + k // 12, k % 12 + 1, 1) for k in range(LEGACY_MONTHS)]
    legacy = legacy_series([float(v) for v in fs["group_revenue_monthly"][1][:12]],
                           [float(v) for v in fs["group_ebitda_monthly"][1][:12]],
                           [float(v) for v in fs["group_opex_monthly"][1][:12]])
    # the drivers' months before the ERP, from the same archive: an engine trained on the earlier years needs its
    # drivers there too (first ledger year's month, a little lower or higher for each year back)
    # the new forecasts' months before the ERP: net income at the ledger's share of EBITDA (it moves with EBITDA, events
    # included), capex from the first ledger year, free cash flow as the cash flow less that capex
    ni_share = sum(fs["net_income_monthly"][1][:12]) / sum(fs["group_ebitda_monthly"][1][:12])
    legacy["net_income_monthly"] = [q3(v * ni_share) for v in legacy["group_ebitda_monthly"]]
    legacy["capex_group_monthly"] = [D(f"{v:.4f}") for v in legacy_back([float(v) for v in capex_by_month[:12]], .05, .08)]
    legacy["free_cash_flow_monthly"] = [o - c for o, c in zip(legacy["operating_cash_flow_monthly"],
                                                              legacy["capex_group_monthly"])]
    for t, growth, wob in (("usd_eur_monthly", 0.0, .004), ("midstream_throughput_monthly", .015, .006),
                           ("refinery_throughput_monthly", .01, .006), ("cost_of_sales_monthly", .04, .01)):
        legacy[t] = [D(f"{v:.4f}") for v in legacy_back([float(v) for v in fs[t][1][:12]], growth, wob)]
    md_cols = (("brent_usd_bbl", 1, .03, .03), ("crack_321_usd_bbl", 3, .02, .04), ("gas_price_usd_mmbtu", 5, .02, .03),
               ("cost_inflation_index", None, .035, 0.0), ("rig_services_index", None, .03, .01),
               ("steel_index", None, .01, .01))
    ci_at = {"cost_inflation_index": 1, "rig_services_index": 3, "steel_index": 4}
    md_now = [[float(mp[i][c]) if c is not None else float(ci[i][ci_at[n]]) for n, c, _, _ in md_cols]
              for i in range(34)]
    md_old = [legacy_back([r[j] for r in md_now[:12]], g, w) for j, (_, _, g, w) in enumerate(md_cols)]
    for k, (_e, _r, f_b, _p) in LEGACY_EVENTS.items():  # Brent, and the crack and gas price with it, move with the events
        md_old[0][k] *= f_b
        md_old[1][k] *= 1 + (f_b - 1) * 0.6
        md_old[2][k] *= 1 + (f_b - 1) * 0.8
    add("fpa_series.market_driver_monthly",
        "period_month date, " + ", ".join(f"{n} numeric(18,4)" for n, *_ in md_cols),
        [(legacy_months[k], *(q3(md_old[j][k]) for j in range(len(md_cols)))) for k in range(LEGACY_MONTHS)]
        + [(closed[i], *(q3(v) for v in md_now[i])) for i in range(34)])
    for t, (col, vals) in fs.items():
        rows = [(closed[i], vals[i]) for i in range(34)]
        if t in legacy:
            rows = list(zip(legacy_months, legacy[t])) + rows
        add(f"fpa_series.{t}", f"period_month date, {col} numeric(18,4)", rows)
    for t, (col, vals) in ops_series.items():
        add(f"fpa_series.{t}", f"period_month date, {col} numeric(18,4)", list(zip(all_months, vals)))

    # predictive: the published runs (demo publication of the documented approved runs, not computed here) -----------
    targets = [month_end(date(y, 9, 1)), month_end(date(y, 10, 1)), month_end(date(y, 11, 1)), month_end(date(y, 12, 1))] + \
              [month_end(date(y + 1, m, 1)) for m in range(1, 5)]
    runs = [(8, "Group EBITDA", "v1.3", "gbm_drivers", "USD m", [1503.4, 1511.3, 1492.2, 1534.9, 1521.0, 1518.4, 1530.2, 1527.7]),
            (9, "Upstream EBITDA", "v1.5", "gbm_drivers", "USD m", [1280.2, 1286.5, 1280.6, 1311.4, 1298.0, 1296.3, 1305.9, 1303.2]),
            (10, "Refining & Marketing EBITDA", "v1.4", "auto_arima", "USD m", [131.0, 132.4, 130.9, 133.1, 131.8, 131.2, 132.6, 132.0]),
            (11, "Midstream & Corporate EBITDA", "v1.4", "gbm_drivers", "USD m", [86.1, 87.0, 84.7, 86.3, 85.6, 85.1, 86.0, 85.9]),
            (12, "Group revenue", "v1.6", "gbm_drivers", "USD m", [2790.4, 2801.7, 2812.4, 2859.6, 2840.2, 2833.0, 2851.8, 2846.5]),
            (13, "Upstream production", "v1.2", "gbm_lags", "kboe/d", [429.5, 430.6, 431.9, 433.7, 433.1, 432.6, 433.4, 433.9])]
    af = []
    for run, pred, ver, fam, unit, vals in runs:
        for t, v in zip(targets, vals):
            w80, w95 = v * .03, v * .05
            af.append((run, pred, ver, fam, date(y, 9, 1), t, "baseline", v, round(v - w80, 1), round(v + w80, 1),
                       round(v - w95, 1), round(v + w95, 1), unit, f"{P['cfo']} (CFO)",
                       datetime(y, 9, 4, 10, 12, tzinfo=TZ)))
    add("predictive.approved_forecast", "forecast_run_id bigint, prediction text, model_version text, model_name text, "
        "prediction_as_of date, target_date date, scenario text, predicted_value double precision, lower_80 double "
        "precision, upper_80 double precision, lower_95 double precision, upper_95 double precision, unit text, "
        "authorized_by text, published_at timestamptz", af)
    assert len(tables) == 56, len(tables)
    return tables


# --------------------------------------------------------------------------------------------- keys

PKS = {
    "erp_fin.legal_entity": "entity_id", "erp_fin.region": "region_id", "erp_fin.cost_centre": "cost_centre_id",
    "erp_fin.gl_account": "account_id", "erp_fin.gl_line": "document_id",
    "erp_fin.below_ebitda": "entity_id, fiscal_period, pl_line", "erp_fin.plan_version": "version_id",
    "erp_fin.plan_line": "version_id, fiscal_period, account_id, cost_centre_id", "erp_fin.budget_code": "budget_code",
    "proc.vendor": "vendor_id", "proc.commitment_document": "document_no", "capex.afe": "afe_id",
    "capex.afe_cost_monthly": "afe_id, fiscal_period", "capex.capex_monthly": "entity_id, fiscal_period",
    "ops.asset": "asset_id", "ops.production_monthly": "asset_id, fiscal_period", "ops.operating_event": "event_id",
    "daily_feed.well_production_daily": "prod_date, well_id", "daily_feed.uptime_daily": "business_date, asset_id",
    "daily_feed.flaring_daily": "flare_date, facility_id", "mkt.market_price_monthly": "price_month",
    "mkt.cost_index_monthly": "index_month", "mkt.fx_rate_monthly": "rate_month, currency_pair",
    "hr.headcount_monthly": "cost_centre_id, headcount_month", "fpa_store.budget_change_request": "request_id",
    "fpa_store.contingency_pool": "entity_id", "fpa_store.doa_rule": "rule_id", "fpa_store.flagged_posting": "flag_id",
    "fpa_store.variance_commentary": "variance_no", "fpa_store.process_task": "project_id, step_id",
    "fpa_store.data_load": "load_id", "fpa_store.mapping_rule": "rule_id", "fpa_store.forecast_series": "prediction",
    "fpa_store.forecast_driver": "prediction, driver_label", "fpa_store.dataset_version": "dataset_version_id",
    "predictive.approved_forecast": "forecast_run_id, target_date",
    **{f"fpa_series.{t}": "period_month" for t in (
        "group_ebitda_monthly", "ebitda_up_monthly", "ebitda_dn_monthly", "ebitda_mc_monthly", "group_revenue_monthly",
        "group_opex_monthly", "upstream_production_monthly", "refinery_throughput_monthly",
        "midstream_throughput_monthly", "brent_monthly", "usd_eur_monthly", "operating_cash_flow_monthly",
        "net_income_monthly", "capex_group_monthly", "free_cash_flow_monthly",
        "market_driver_monthly", "cost_of_sales_monthly", "uptime_monthly", "flaring_monthly")},
}
FKS = [  # table, column, referenced table, referenced column
    ("erp_fin.cost_centre", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("erp_fin.cost_centre", "region_id", "erp_fin.region", "region_id"),
    ("erp_fin.cost_centre", "budget_code", "erp_fin.budget_code", "budget_code"),
    ("erp_fin.cost_centre", "asset_id", "ops.asset", "asset_id"),
    ("erp_fin.gl_line", "account_id", "erp_fin.gl_account", "account_id"),
    ("erp_fin.below_ebitda", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("erp_fin.gl_line", "cost_centre_id", "erp_fin.cost_centre", "cost_centre_id"),
    ("erp_fin.plan_line", "version_id", "erp_fin.plan_version", "version_id"),
    ("erp_fin.plan_line", "account_id", "erp_fin.gl_account", "account_id"),
    ("erp_fin.plan_line", "cost_centre_id", "erp_fin.cost_centre", "cost_centre_id"),
    ("erp_fin.budget_code", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("erp_fin.budget_code", "region_id", "erp_fin.region", "region_id"),
    ("proc.vendor", "region_id", "erp_fin.region", "region_id"),
    ("proc.commitment_document", "budget_code", "erp_fin.budget_code", "budget_code"),
    ("proc.commitment_document", "vendor_id", "proc.vendor", "vendor_id"),
    ("capex.afe", "afe_id", "erp_fin.budget_code", "budget_code"),
    ("capex.afe", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("capex.afe", "region_id", "erp_fin.region", "region_id"),
    ("capex.afe_cost_monthly", "afe_id", "capex.afe", "afe_id"),
    ("capex.capex_monthly", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("capex.cost_move", "from_afe_id", "capex.afe", "afe_id"),
    ("capex.cost_move", "to_afe_id", "capex.afe", "afe_id"),
    ("capex.cost_move", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("ops.asset", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("ops.asset", "region_id", "erp_fin.region", "region_id"),
    ("ops.production_monthly", "asset_id", "ops.asset", "asset_id"),
    ("ops.operating_event", "asset_id", "ops.asset", "asset_id"),
    ("daily_feed.well_production_daily", "asset_id", "ops.asset", "asset_id"),
    ("daily_feed.uptime_daily", "asset_id", "ops.asset", "asset_id"),
    ("daily_feed.flaring_daily", "facility_id", "ops.asset", "asset_id"),
    ("hr.headcount_monthly", "cost_centre_id", "erp_fin.cost_centre", "cost_centre_id"),
    ("fpa_store.budget_change_request", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("fpa_store.contingency_pool", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("fpa_store.flagged_posting", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("fpa_store.variance_commentary", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("fpa_store.forecast_series", "entity_id", "erp_fin.legal_entity", "entity_id"),
    ("fpa_store.forecast_driver", "prediction", "fpa_store.forecast_series", "prediction"),
    ("fpa_store.dataset_version", "prediction", "fpa_store.forecast_series", "prediction"),
    ("predictive.approved_forecast", "prediction", "fpa_store.forecast_series", "prediction"),
]
SCHEMA_TEXT = {
    "erp_fin": "ERP finance: legal entities, regions, cost centres, chart of accounts, posted general ledger lines, "
               "plan versions and plan lines, budget codes.",
    "proc": "Procurement: vendors and the documents that commit budget (PR, PO, release orders, contracts).",
    "capex": "Projects and capex: authorisations for expenditure, their monthly cost, capex by entity, cost moves.",
    "ops": "Production historian: assets, monthly production against plan, operating events.",
    "daily_feed": "Daily operational feed: well production, plant uptime and flaring per day.",
    "mkt": "Market data and treasury: Brent, crack spread and gas against the price deck, cost indices, FX rates.",
    "hr": "HR system: headcount and payroll by cost centre and month.",
    "fpa_store": "FP&A working store: change requests, contingency, delegation of authority, flags, commentary, "
                 "process steps, data loads, mapping rules and forecast specifications.",
    "fpa_series": "Monthly series the forecast engine trains on, derived from the general ledger and operations; the "
                  "predictions' months before the ERP come from the legacy management-reporting archive.",
    "predictive": "Published (approved) forecasts read by the dashboards.",
}


# --------------------------------------------------------------------------------------------- write

def _dsn(db: str) -> str:
    return (f"host={os.environ.get('POSTGRES_HOST', '127.0.0.1')} port={os.environ.get('POSTGRES_PORT', '5432')} "
            f"user={os.environ.get('POSTGRES_USER', 'postgres')} password={os.environ.get('POSTGRES_PASSWORD', '')} "
            f"dbname={db}")


def write(tables: dict, reset: bool) -> dict[str, list[str]]:
    import psycopg  # noqa: PLC0415

    with psycopg.connect(_dsn("postgres"), autocommit=True) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (TARGET_DB,)).fetchone():
            admin.execute(f'CREATE DATABASE "{TARGET_DB}"')
    report: dict[str, list[str]] = {"pk": [], "fk": [], "skipped": []}
    with psycopg.connect(_dsn(TARGET_DB)) as pg:
        assert pg.execute("SELECT current_database()").fetchone()[0] == TARGET_DB
        schemas = sorted({t.split(".")[0] for t in tables})
        existing = {r[0] for r in pg.execute("SELECT schema_name FROM information_schema.schemata")}
        if (set(schemas) - {"predictive"}) & existing and not reset:
            raise SystemExit(f"{TARGET_DB} already has the schemas; rerun with --reset to rebuild them.")
        for s in schemas:
            if s == "predictive":  # the forecast engine publishes here too (FF-PF-13): never drop its rows or its table
                pg.execute('CREATE SCHEMA IF NOT EXISTS "predictive"')
                continue
            pg.execute(f'DROP SCHEMA IF EXISTS "{s}" CASCADE')
            pg.execute(f'CREATE SCHEMA "{s}"')
            pg.execute(f'COMMENT ON SCHEMA "{s}" IS %s'.replace("%s", "'" + SCHEMA_TEXT[s].replace("'", "''") + "'"))
        engine_table = bool(pg.execute("SELECT 1 FROM pg_description d JOIN pg_class c ON c.oid = d.objoid "
                                       "WHERE c.oid = to_regclass('predictive.approved_forecast') AND d.objsubid = 0 "
                                       "AND d.description LIKE 'Approved forecasts published by Predictive%'"
                                       ).fetchone())
        for name, (cols, rows) in tables.items():
            s, t = name.split(".")
            if name == "predictive.approved_forecast" and pg.execute(
                    "SELECT to_regclass('predictive.approved_forecast')").fetchone()[0]:
                # the table and the engine's publications stay, with their owner (the writer role): only the demo runs'
                # own rows are written again
                pg.execute("DELETE FROM predictive.approved_forecast WHERE forecast_run_id = ANY(%s)",
                           (sorted({r[0] for r in rows}),))
                have = {r[0] for r in pg.execute("SELECT column_name FROM information_schema.columns WHERE "
                                                 "table_schema='predictive' AND table_name='approved_forecast'")}
                keep = [i for i, (c, _) in enumerate(cols) if c in have]  # the engine's table has no model_name
                with pg.cursor().copy(f'COPY "{s}"."{t}" ({", ".join(cols[i][0] for i in keep)}) FROM STDIN') as cp:
                    for r in rows:
                        cp.write_row([r[i] for i in keep])
                continue
            pg.execute(f'CREATE TABLE "{s}"."{t}" (' + ", ".join(f'"{c}" {ty}' for c, ty in cols) + ")")
            with pg.cursor().copy(f'COPY "{s}"."{t}" FROM STDIN') as cp:
                for r in rows:
                    cp.write_row(r)
        if not engine_table:  # a table the engine created keeps its own description
            pg.execute("COMMENT ON TABLE predictive.approved_forecast IS 'Demo publication of the approved forecast "
                       "runs documented for Corvane (fictional): written by the generator, not computed by the forecast "
                       "engine.'")
        pg.execute(f"COMMENT ON DATABASE {TARGET_DB} IS 'Corvane Energy Group: synthetic demo data. The company, "
                   "people, sites, vendors and every figure are fictional.'")
        for name, cols in PKS.items():
            try:
                with pg.transaction():
                    pg.execute(f"ALTER TABLE {name} ADD PRIMARY KEY ({cols})")
                report["pk"].append(name)
            except psycopg.Error as exc:
                report["skipped"].append(f"PK {name}: {exc.diag.message_primary}")
        for t, c, rt, rc in FKS:
            try:
                with pg.transaction():
                    pg.execute(f"ALTER TABLE {t} ADD FOREIGN KEY ({c}) REFERENCES {rt} ({rc})")
                report["fk"].append(f"{t}.{c}")
            except psycopg.Error as exc:
                report["skipped"].append(f"FK {t}.{c}: {exc.diag.message_primary}")
    return report


def split_sources(tables: dict) -> None:
    """Copy the source-system schemas into their own catalog-visible databases (corvane_* only)."""
    import psycopg  # noqa: PLC0415

    for db, schemas in SPLIT.items():
        assert db.startswith("corvane_") and db != TARGET_DB
        with psycopg.connect(_dsn("postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')
            admin.execute(f'CREATE DATABASE "{db}"')
            admin.execute(f"COMMENT ON DATABASE \"{db}\" IS 'Corvane Energy Group source system copy: synthetic, "
                          "fictional data.'")
        with psycopg.connect(_dsn(db)) as pg:
            for name, (cols, rows) in tables.items():
                s, t = name.split(".")
                if s not in schemas:
                    continue
                pg.execute(f'CREATE SCHEMA IF NOT EXISTS "{s}"')
                pg.execute(f'CREATE TABLE "{s}"."{t}" (' + ", ".join(f'"{c}" {ty}' for c, ty in cols) + ")")
                with pg.cursor().copy(f'COPY "{s}"."{t}" FROM STDIN') as cp:
                    for r in rows:
                        cp.write_row(r)
                if name in PKS:
                    pg.execute(f"ALTER TABLE {name} ADD PRIMARY KEY ({PKS[name]})")


def regrant_readonly(dbs: list[str]) -> list[str]:
    """--reset drops and recreates the schemas, and the grants of the per-database read-only role (ro_<db>,
    scripts/provision_readonly_roles.sql step 5) go with them: give them back where the role exists."""
    import psycopg  # noqa: PLC0415

    done = []
    for db in dbs:
        role = f"ro_{db}"
        with psycopg.connect(_dsn(db), autocommit=True) as pg:
            if not pg.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                continue
            for (s,) in pg.execute("SELECT nspname FROM pg_namespace WHERE nspname NOT IN ('pg_catalog', "
                                   "'information_schema') AND nspname NOT LIKE 'pg\\_%'").fetchall():
                pg.execute(f'GRANT USAGE ON SCHEMA "{s}" TO "{role}"')
                pg.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA "{s}" TO "{role}"')
            done.append(role)
    return done


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--asof", default="2026-11-01")
    ap.add_argument("--reset", action="store_true", help="rebuild the schemas of corvane_energy_group")
    ap.add_argument("--split", action="store_true", help="also copy the source schemas into corvane_* databases")
    ap.add_argument("--loads-until", default=date.today().isoformat(),
                    help="the day the warehouse is read: the daily loads run up to it and open process steps are planned from it (default today)")
    a = ap.parse_args()
    tables = generate(date.fromisoformat(a.asof), date.fromisoformat(a.loads_until))
    rep = write(tables, a.reset)
    # the draft FY27 budget, derived in SQL from LE-10, and the FP&A team's named what-ifs
    from dev_tools.seed_corvane_fy27_budget import seed as seed_fy27  # noqa: PLC0415
    from dev_tools.seed_corvane_scenarios import seed as seed_scenarios  # noqa: PLC0415

    print(f"Budget FY27 v1 (draft): {seed_fy27():,} plan lines; scenario presets: {seed_scenarios()} rows")
    if a.split:
        split_sources(tables)
        # the source systems are copied from the generated rows: the FY27 budget, added to the warehouse above, is
        # written into the source systems that hold its tables too, so source and warehouse reconcile
        for db in SPLIT:
            seed_fy27(db)
    print("read-only roles granted again:", ", ".join(regrant_readonly([TARGET_DB, *(SPLIT if a.split else ())])) or "none")
    for name, (_c, rows) in tables.items():
        print(f"{name:45s} {len(rows):>7,}")
    print(f"{len(tables)} tables, {sum(len(r) for _c, r in tables.values()):,} rows; "
          f"{len(rep['pk'])} primary keys, {len(rep['fk'])} foreign keys; skipped: {rep['skipped']}")


if __name__ == "__main__":
    main()
