"""What each kind of organisation produces in a business day, per source system.

An organisation's feed is a set of source systems, each its own database (``FeedSystem.database``), each with tables
of one row per business date and key. The rows are generated, not real: deterministic per (organisation, date), so
a rerun writes the same day again, and shaped by what drives that business:

* **oil and gas** (Azirra, Qarnet) — well output declining over the year with rising water cut, unplanned downtime,
  crude and gas liftings priced at the day's Brent and Henry Hub plus a grade differential, flaring as a share of gas;
* **distribution and logistics** (Cedarline) — distribution centres with a working-week and peak-season pattern,
  transport lanes whose fuel cost follows the diesel price, sales per channel;
* **banking** (Sahra) — loan originations and repayments per product priced at SOFR plus a product spread, deposit
  balances with rate-sensitive growth, delinquency buckets that roll forward.

Every amount that depends on a price records the price it used, so a figure can be traced to the market value.
"""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .market import Prices

AED_PER_USD = 3.6725  # the UAE dirham's fixed peg to the US dollar
LITRES_PER_GALLON = 3.785411784
YEAR_START = date(2026, 1, 1)


@dataclass(frozen=True)
class FeedTable:
    name: str
    columns: str  # column DDL after business_date, without the key
    key: tuple[str, ...]  # the key next to business_date
    measures: tuple[str, ...]  # summed and checked source ↔ warehouse; never negative
    rows: Callable[[date, Ctx], list[dict[str, Any]]]


@dataclass(frozen=True)
class FeedSystem:
    database: str
    label: str  # the system it simulates
    tables: tuple[FeedTable, ...]


@dataclass
class Ctx:
    tenant_id: str
    currency: str
    prices: Prices
    weekend: tuple[int, ...]  # weekday numbers (Mon=0) of the local weekend
    cache: dict[str, Any] = field(default_factory=dict)

    def rng(self, day: date, *salt: str) -> random.Random:
        h = hashlib.sha256("|".join((self.tenant_id, day.isoformat(), *salt)).encode()).hexdigest()
        return random.Random(int(h[:16], 16))

    def local(self, usd: float, day: date) -> float:
        """A USD amount in the organisation's currency: AED at the peg, EUR at the day's ECB rate."""
        if self.currency == "AED":
            return usd * AED_PER_USD
        if self.currency == "EUR":
            return usd / self.prices.on("eurusd", day)
        return usd


def _stable(tenant: str, *salt: str) -> random.Random:
    """A generator for what does not change day to day (a well's initial rate, a centre's size)."""
    return random.Random(int(hashlib.sha256("|".join((tenant, *salt)).encode()).hexdigest()[:16], 16))


def _r(x: float, n: int = 2) -> float:
    return round(max(0.0, x), n)


def _years(day: date) -> float:
    return (day - YEAR_START).days / 365.25


# ------------------------------------------------------------------------------------------- oil and gas


def _code(field_name: str) -> str:
    words = field_name.split()
    return "".join(w[0] for w in words).upper() if len(words) > 1 else field_name[:3].upper()


def _wells(ctx: Ctx, fields: tuple[str, ...], per_field: int) -> list[dict[str, Any]]:
    key = "wells"
    if key not in ctx.cache:
        out = []
        for f in fields:
            for i in range(1, per_field + 1):
                g = _stable(ctx.tenant_id, f, str(i))
                out.append({
                    "well_id": f"{_code(f)}-{i:02d}", "field": f,
                    "qi": g.uniform(650, 3200),  # initial oil rate, bbl/d
                    "decline": g.uniform(0.06, 0.22),  # exponential decline per year
                    "wc0": g.uniform(0.08, 0.45),  # water cut at the start of the year
                    "gor": g.uniform(550, 1350),  # gas-oil ratio, scf/bbl
                })
        ctx.cache[key] = out
    return ctx.cache[key]


def _production(day: date, ctx: Ctx, fields: tuple[str, ...], per_field: int) -> list[dict[str, Any]]:
    rows = []
    t = _years(day)
    for w in _wells(ctx, fields, per_field):
        g = ctx.rng(day, w["well_id"])
        down = g.random() < 0.035
        hours = 24.0 if not down else _r(g.uniform(0, 18), 1)
        oil = w["qi"] * math.exp(-w["decline"] * t) * g.gauss(1, 0.035) * hours / 24
        wc = min(0.92, w["wc0"] + 0.06 * t + g.gauss(0, 0.01))
        rows.append({
            "well_id": w["well_id"], "field": w["field"], "on_stream_hours": hours,
            "oil_bbl": _r(oil, 1), "gas_mscf": _r(oil * w["gor"] / 1000 * g.gauss(1, 0.03), 1),
            "water_bbl": _r(oil * wc / (1 - wc), 1), "downtime_reason": "unplanned trip" if down else None,
        })
    return rows


def _day_totals(day: date, ctx: Ctx, fields: tuple[str, ...], per_field: int) -> tuple[float, float]:
    key = f"tot:{day}"
    if key not in ctx.cache:
        p = _production(day, ctx, fields, per_field)
        ctx.cache[key] = (sum(r["oil_bbl"] for r in p), sum(r["gas_mscf"] for r in p))
    return ctx.cache[key]


def _liftings(day: date, ctx: Ctx, fields: tuple[str, ...], per_field: int) -> list[dict[str, Any]]:
    oil, gas = _day_totals(day, ctx, fields, per_field)
    brent, hh = ctx.prices.on("brent", day), ctx.prices.on("henry_hub", day)
    g = ctx.rng(day, "lift")
    rows = []
    for grade, share, diff in (("Export blend", 0.78, 1.15), ("Condensate", 0.22, -2.40)):
        vol = oil * share * g.uniform(0.9, 1.08)  # sold volume swings around output with storage
        price = brent + diff
        rows.append({"product": grade, "unit": "bbl", "volume": _r(vol, 1), "benchmark": "Brent",
                     "benchmark_price_usd": brent, "differential_usd": diff, "price_usd": _r(price, 4),
                     "amount_usd": _r(vol * price), "amount_local": _r(ctx.local(vol * price, day)), "currency": ctx.currency})
    mmbtu = gas * 1.037 * 0.82  # MMBtu per mscf, after shrinkage and fuel use
    price = hh + 0.45
    rows.append({"product": "Sales gas", "unit": "MMBtu", "volume": _r(mmbtu, 1), "benchmark": "Henry Hub",
                 "benchmark_price_usd": hh, "differential_usd": 0.45, "price_usd": _r(price, 4),
                 "amount_usd": _r(mmbtu * price), "amount_local": _r(ctx.local(mmbtu * price, day)), "currency": ctx.currency})
    return rows


def _flaring(day: date, ctx: Ctx, fields: tuple[str, ...], per_field: int) -> list[dict[str, Any]]:
    _, gas = _day_totals(day, ctx, fields, per_field)
    rows = []
    for f in fields:
        g = ctx.rng(day, "flare", f)
        upset = g.random() < 0.05
        share = g.uniform(0.008, 0.02) * (g.uniform(3, 7) if upset else 1)
        mscf = gas / len(fields) * share
        rows.append({"field": f, "flared_mscf": _r(mscf, 1), "co2e_t": _r(mscf * 0.0551 * 1.02, 2),
                     "event": "process upset" if upset else "routine"})
    return rows


def oil_and_gas(prefix: str, fields: tuple[str, ...], per_field: int) -> tuple[FeedSystem, ...]:
    a = (fields, per_field)
    return (
        FeedSystem(f"{prefix}_scada_daily", "SCADA / production historian", (
            FeedTable("well_production_daily",
                      "well_id text, field text, on_stream_hours numeric, oil_bbl numeric, gas_mscf numeric, "
                      "water_bbl numeric, downtime_reason text", ("well_id",), ("oil_bbl", "gas_mscf", "water_bbl"),
                      lambda d, c: _production(d, c, *a)),
        )),
        FeedSystem(f"{prefix}_trading", "Crude and gas marketing (ETRM)", (
            FeedTable("lifting_daily",
                      "product text, unit text, volume numeric, benchmark text, benchmark_price_usd numeric, "
                      "differential_usd numeric, price_usd numeric, amount_usd numeric, amount_local numeric, "
                      "currency text", ("product",), ("volume", "amount_usd", "amount_local"),
                      lambda d, c: _liftings(d, c, *a)),
        )),
        FeedSystem(f"{prefix}_hse_flaring", "HSE / environmental reporting", (
            FeedTable("flaring_daily", "field text, flared_mscf numeric, co2e_t numeric, event text", ("field",),
                      ("flared_mscf", "co2e_t"), lambda d, c: _flaring(d, c, *a)),
        )),
    )


# ------------------------------------------------------------------------------------ distribution and logistics

CENTRES = (("DC Rotterdam", 1.35), ("DC Antwerp", 1.0), ("DC Lyon", 0.8), ("DC Milan", 0.75), ("DC Poznan", 0.9))
LANES = (("Rotterdam–Paris", 470), ("Rotterdam–Frankfurt", 450), ("Antwerp–Lyon", 760), ("Milan–Munich", 490),
         ("Poznan–Berlin", 270), ("Lyon–Barcelona", 640))
CHANNELS = (("Retail stores", 180.0, 0.64), ("Wholesale", 2400.0, 0.78), ("E-commerce", 85.0, 0.58))


def _season(day: date) -> float:
    """A peak from mid-November to Christmas, a dip in August, slow growth."""
    peak = 1.28 if (day.month == 11 and day.day >= 15) or (day.month == 12 and day.day <= 22) else 1.0
    summer = 0.86 if day.month == 8 else 1.0
    growth = 1 + 0.035 * _years(day)
    return peak * summer * growth


def _activity(day: date, ctx: Ctx) -> float:
    """Warehouses and trucks: a working week, Saturdays light, Sundays near idle."""
    wd = day.weekday()
    return (0.32 if wd == 5 else 0.06 if wd == 6 else 1.06 if wd in (0, 1) else 1.0) * _season(day)


def _throughput(day: date, ctx: Ctx) -> list[dict[str, Any]]:
    rows = []
    for name, size in CENTRES:
        g = ctx.rng(day, name)
        orders = 1450 * size * _activity(day, ctx) * g.gauss(1, 0.06)
        lines = orders * g.uniform(3.1, 3.7)
        rows.append({"centre": name, "orders_shipped": round(max(0, orders)), "lines_picked": round(max(0, lines)),
                     "pallets_out": round(max(0, orders / 9.5)), "labour_hours": _r(lines / 92 + 40 * size, 1),
                     "pick_errors": max(0, round(lines * g.uniform(0.0009, 0.0024)))})
    return rows


def _transport(day: date, ctx: Ctx) -> list[dict[str, Any]]:
    diesel_usd_gal = ctx.prices.on("diesel", day)
    eur_l = diesel_usd_gal / LITRES_PER_GALLON / ctx.prices.on("eurusd", day)
    rows = []
    for lane, km in LANES:
        g = ctx.rng(day, lane)
        trips = max(0, round(9 * _activity(day, ctx) * g.gauss(1, 0.12)))
        dist = trips * km * 2  # out and back
        litres = dist * g.uniform(0.29, 0.33)
        rows.append({"lane": lane, "trips": trips, "km": _r(dist, 0), "fuel_litres": _r(litres, 0),
                     "diesel_usd_per_gal": diesel_usd_gal, "diesel_eur_per_litre": _r(eur_l, 4),
                     "fuel_cost_eur": _r(litres * eur_l), "freight_cost_eur": _r(litres * eur_l + dist * 0.92)})
    return rows


def _sales(day: date, ctx: Ctx) -> list[dict[str, Any]]:
    rows = []
    for channel, aov, cogs in CHANNELS:
        g = ctx.rng(day, channel)
        # shops trade on Saturdays; e-commerce also on Sundays
        boost = {"Retail stores": (1.0, 1.0, 1.0, 1.0, 1.1, 1.45, 0.25), "Wholesale": None,
                 "E-commerce": (1.1, 1.0, 1.0, 1.0, 0.95, 0.9, 1.2)}[channel]
        act = _activity(day, ctx) if boost is None else boost[day.weekday()] * _season(day)
        base = {"Retail stores": 2100, "Wholesale": 140, "E-commerce": 3900}[channel]
        orders = max(0, round(base * act * g.gauss(1, 0.07)))
        revenue = orders * aov * g.gauss(1, 0.03)
        discount = revenue * g.uniform(0.02, 0.07)
        rows.append({"channel": channel, "orders": orders, "gross_revenue_eur": _r(revenue),
                     "discounts_eur": _r(discount), "net_revenue_eur": _r(revenue - discount),
                     "cogs_eur": _r((revenue - discount) * cogs * g.gauss(1, 0.01))})
    return rows


def distribution(prefix: str) -> tuple[FeedSystem, ...]:
    return (
        FeedSystem(f"{prefix}_wms", "Warehouse management (WMS)", (
            FeedTable("dc_throughput_daily",
                      "centre text, orders_shipped integer, lines_picked integer, pallets_out integer, "
                      "labour_hours numeric, pick_errors integer", ("centre",),
                      ("orders_shipped", "lines_picked", "labour_hours"), _throughput),
        )),
        FeedSystem(f"{prefix}_tms", "Transport management (TMS)", (
            FeedTable("transport_lane_daily",
                      "lane text, trips integer, km numeric, fuel_litres numeric, diesel_usd_per_gal numeric, "
                      "diesel_eur_per_litre numeric, fuel_cost_eur numeric, freight_cost_eur numeric", ("lane",),
                      ("km", "fuel_litres", "fuel_cost_eur", "freight_cost_eur"), _transport),
        )),
        FeedSystem(f"{prefix}_commerce", "Order management / point of sale", (
            FeedTable("sales_channel_daily",
                      "channel text, orders integer, gross_revenue_eur numeric, discounts_eur numeric, "
                      "net_revenue_eur numeric, cogs_eur numeric", ("channel",),
                      ("orders", "gross_revenue_eur", "net_revenue_eur", "cogs_eur"), _sales),
        )),
    )


# ------------------------------------------------------------------------------------------------- banking

LOANS = (  # product, daily originations on a working day, average ticket USD, spread over SOFR (pp), term months,
    # outstanding book USD: about 22 bn of loans against 27 bn of deposits, a loan-to-deposit ratio near 80 %
    ("Mortgage", 14, 410_000, 1.95, 300, 8.5e9), ("Personal loan", 260, 21_000, 6.4, 48, 4.2e9),
    ("Auto loan", 120, 33_000, 3.9, 60, 2.1e9), ("SME term loan", 22, 380_000, 3.6, 36, 6.0e9),
    ("Credit card", 640, 4_200, 17.5, 0, 1.1e9),
)
DEPOSITS = (("Current accounts", 9.8e9, 0.0), ("Savings", 6.1e9, 0.45), ("Term deposits", 11.4e9, 0.92))
BUCKETS = (("1-30 dpd", 0.034), ("31-60 dpd", 0.0105), ("61-90 dpd", 0.0052), ("90+ dpd", 0.0128))


def _working(day: date, ctx: Ctx) -> float:
    return 0.18 if day.weekday() in ctx.weekend else 1.0


def _originations(day: date, ctx: Ctx) -> list[dict[str, Any]]:
    sofr = ctx.prices.on("sofr", day)
    rows = []
    for product, n, ticket, spread, term, _ in LOANS:
        g = ctx.rng(day, product)
        # demand softens when rates are high (elasticity around a 4% base)
        demand = _working(day, ctx) * (1 - 0.06 * (sofr - 4.0)) * (1 + 0.04 * _years(day))
        count = max(0, round(n * demand * g.gauss(1, 0.1)))
        amount = count * ticket * g.gauss(1, 0.05)
        rows.append({"product": product, "loans": count, "amount_usd": _r(amount), "sofr_pct": sofr,
                     "spread_pct": spread, "rate_pct": _r(sofr + spread, 3), "term_months": term})
    return rows


def _repayments(day: date, ctx: Ctx) -> list[dict[str, Any]]:
    sofr = ctx.prices.on("sofr", day)
    rows = []
    for product, _, _, spread, term, book in LOANS:
        g = ctx.rng(day, "repay", product)
        book *= 1 + 0.04 * _years(day)
        # instalments fall on working days: an amortising book over its term, cards about 5 % of the balance a month
        per_day = book / (term / 12 * 250) * 0.6 if term else book * 0.05 / 22
        scheduled = per_day * _working(day, ctx) * g.gauss(1, 0.03)
        rows.append({"product": product, "outstanding_usd": _r(book), "scheduled_usd": _r(scheduled),
                     "prepaid_usd": _r(scheduled * g.uniform(0.03, 0.14)),
                     "interest_usd": _r(book * (sofr + spread) / 100 / 365)})
    return rows


def _deposits(day: date, ctx: Ctx) -> list[dict[str, Any]]:
    sofr = ctx.prices.on("sofr", day)
    rows = []
    for product, base, beta in DEPOSITS:
        g = ctx.rng(day, product)
        t = _years(day)
        drift = 0.05 + 0.03 * beta  # rate-paying products grow faster
        month_end = 1.012 if day.day >= 27 and product == "Current accounts" else 1.0  # salaries land
        bal = base * math.exp(drift * t) * month_end * (1 + 0.004 * math.sin(day.toordinal() / 9)) * g.gauss(1, 0.0015)
        rate = sofr * beta
        rows.append({"product": product, "balance_usd": _r(bal), "rate_paid_pct": _r(rate, 3),
                     "interest_expense_usd": _r(bal * rate / 100 / 365)})
    return rows


def _delinquency(day: date, ctx: Ctx) -> list[dict[str, Any]]:
    sofr = ctx.prices.on("sofr", day)
    accounts = 412_000 * (1 + 0.04 * _years(day))
    exposure = 2.6e10 * (1 + 0.05 * _years(day))
    rows = []
    for bucket, share in BUCKETS:
        g = ctx.rng(day, bucket)
        stress = 1 + 0.05 * (sofr - 4.0) + 0.08 * math.sin(day.toordinal() / 30)  # a month-end cycle and rates
        s = share * stress * g.gauss(1, 0.03)
        rows.append({"bucket": bucket, "accounts": round(accounts * s), "exposure_usd": _r(exposure * s * 0.8),
                     "cured_accounts": round(accounts * s * g.uniform(0.04, 0.09) * _working(day, ctx))})
    return rows


def banking(prefix: str) -> tuple[FeedSystem, ...]:
    return (
        FeedSystem(f"{prefix}_core_banking", "Core banking (loans)", (
            FeedTable("loan_origination_daily",
                      "product text, loans integer, amount_usd numeric, sofr_pct numeric, spread_pct numeric, "
                      "rate_pct numeric, term_months integer", ("product",), ("loans", "amount_usd"), _originations),
            FeedTable("loan_repayment_daily", "product text, outstanding_usd numeric, scheduled_usd numeric, "
                      "prepaid_usd numeric, interest_usd numeric", ("product",), ("scheduled_usd", "prepaid_usd", "interest_usd"),
                      _repayments),
        )),
        FeedSystem(f"{prefix}_treasury", "Treasury / ALM", (
            FeedTable("deposit_balance_daily", "product text, balance_usd numeric, rate_paid_pct numeric, "
                      "interest_expense_usd numeric", ("product",), ("balance_usd", "interest_expense_usd"), _deposits),
        )),
        FeedSystem(f"{prefix}_collections", "Collections", (
            FeedTable("delinquency_daily", "bucket text, accounts integer, exposure_usd numeric, "
                      "cured_accounts integer", ("bucket",), ("accounts", "exposure_usd"), _delinquency),
        )),
    )


# ------------------------------------------------------------------------------------------- per organisation


@dataclass(frozen=True)
class Profile:
    kind: str
    prefix: str
    weekend: tuple[int, ...]
    systems: tuple[FeedSystem, ...]
    headline: tuple[str, str, str]  # (system database, table, measure) the admin view charts


def _sector_profile(prefix: str, sector: str) -> Profile | None:
    gulf = (5, 6)  # the UAE's Saturday-Sunday weekend since 2022
    if sector in ("energy", "oil_gas_upstream"):
        fields = ("Rawda", "Qasr", "Nakhla") if prefix == "qarnet" else ("Basin North", "Basin South")
        systems = oil_and_gas(prefix, fields, 10 if prefix == "qarnet" else 12)
        return Profile("oil and gas", prefix, gulf, systems,
                       (systems[1].database, "lifting_daily", "amount_usd"))
    if sector == "distribution_logistics":
        systems = distribution(prefix)
        return Profile("distribution and logistics", prefix, (5, 6), systems,
                       (systems[2].database, "sales_channel_daily", "net_revenue_eur"))
    if sector == "banking":
        systems = banking(prefix)
        return Profile("banking", prefix, gulf, systems,
                       (systems[0].database, "loan_origination_daily", "amount_usd"))
    return None


PREFIX = {"sahra_gulf_bank": "sahra", "demo_mena_energy_001": "azirra", "cedarline_group": "cedarline",
          "qarnet_energy_group": "qarnet"}


def profile_for(tenant_id: str, sector: str) -> Profile | None:
    return _sector_profile(PREFIX.get(tenant_id, tenant_id.split("_")[0]), sector)


def feed_databases(tenant_id: str, sector: str) -> tuple[str, ...]:
    p = profile_for(tenant_id, sector)
    return tuple(s.database for s in p.systems) if p else ()
