"""Synthetic oil & gas company for the Azirra Basin Energy demo tenant (demo_mena_energy_001).

Everything here is invented: company, basins, fields, wells, plants, terminals, counterparties, suppliers, people and
every figure. Nothing describes a real facility, company or production statistic.

One database per tenant (`demo_mena_energy_001`), one schema per synthetic source system, so the catalog shows them as
separate sources:

  well_ops        basins, fields, wells, daily well production (with late-arriving, provisional rows)
  petro_scada     plant gas throughput (daily) and hourly compressor telemetry
  eam_maint       facilities, equipment, maintenance work orders, downtime events
  logistics_tms   pipeline segments, daily pipeline transfers, terminal storage, crude cargoes
  crm_contracts   counterparties and sales contracts (price basis, currency)
  erp_finance     suppliers, commercial invoices, revenue allocation, monthly operating costs, purchase orders, FX
  hse_portal      safety events and worked hours
  env_reporting   daily flaring and monthly emission estimates (illustrative formulas, not certified)
  market_context  synthetic benchmark prices and macro series with publication vintages
  demo_meta       source systems, dataset version, metric definitions (glossary)

The drivers are coherent, not independent random columns: Arps decline and shut-ins drive well output; compressor
availability caps gas throughput (the excess is choked at gas wells or flared); pipelines move field oil to terminal
tanks; cargoes lift from the tanks; invoices price cargoes on the benchmark plus the contract differential; revenue is
allocated back to fields by delivered volume; costs, flaring, emissions and HSE follow activity.

The narrative for the demo: in Aug-Oct 2026 Eastern Operations is less profitable although its oil output is stable,
because (1) compressor C-202 at the East Gas Plant failed after deferred preventive maintenance (gas throughput lost,
more flaring), (2) the term contract at Saffa terminal renewed with a wider discount, (3) emergency repair spend, and
(4) a lower benchmark price that hits both divisions.

Usage (from the repo root, against the compose Postgres):
    .venv/bin/python dev_tools/gen_azirra_energy.py [--profile small|medium|large] [--reset]

Deterministic: seed 42173, demo_version abe-2026.10-v1. `--reset` drops and recreates only this tenant's database.
"""

from __future__ import annotations

import argparse
import warnings
import io
import os
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import psycopg
from psycopg import sql

warnings.filterwarnings("ignore", category=DeprecationWarning)

SEED = 42173
DEMO_VERSION = "abe-2026.10-v1"
TENANT = "demo_mena_energy_001"
DB = TENANT
START, END = date(2023, 11, 1), date(2026, 10, 31)
DAYS = pd.date_range(START, END, freq="D")
N = len(DAYS)
MONTHS = pd.period_range(START, END, freq="M")
BOE_MSCF = 6.0  # Mscf per barrel of oil equivalent (documented conversion)
MMBTU_PER_MSCF = 1.035
LOCAL_TZ_OFFSET = 4  # Asia/Dubai, UTC+4, no daylight saving

PROFILES = {
    # sensor_step_h: hours between SCADA readings; procurement per month
    "small": {"sensor_step_h": 6, "po_per_month": 40, "near_miss_per_month": 15},
    "medium": {"sensor_step_h": 1, "po_per_month": 80, "near_miss_per_month": 30},
    "large": {"sensor_step_h": 1, "po_per_month": 160, "near_miss_per_month": 60},
}


def day_index(d: date) -> int:
    return (d - START).days


# ----------------------------------------------------------------------------------------------- master data

ZONES = [  # fictional operating zones (internal labels)
    ("NORTH_GULF", "North Gulf zone"),
    ("CENTRAL_DESERT", "Central Desert zone"),
    ("COASTAL_CORRIDOR", "Coastal Corridor zone"),
    ("WESTERN_BASIN", "Western Basin zone"),
]
DIVISIONS = [("DIV-E", "Eastern Operations"), ("DIV-W", "Western Operations")]
BASINS = [("BSN-NAH", "Nahran Basin"), ("BSN-SAR", "Sarab Basin"), ("BSN-WTM", "Wadi Tamar Basin")]
# field_id, name, basin, zone, division, kind, wells, plant, terminal, pipeline
FIELDS = [
    ("FLD-ZAF", "Zafran Field", "BSN-NAH", "NORTH_GULF", "DIV-E", "oil", 14, "FAC-EGP", "FAC-TSF", "PL-01"),
    ("FLD-LAY", "Layan Field", "BSN-NAH", "COASTAL_CORRIDOR", "DIV-E", "mixed", 12, "FAC-EGP", "FAC-TSF", "PL-02"),
    ("FLD-THA", "Tharwa Field", "BSN-SAR", "COASTAL_CORRIDOR", "DIV-E", "gas", 10, "FAC-EGP", "FAC-TSF", "PL-02"),
    ("FLD-HAD", "Hadeel Field", "BSN-SAR", "CENTRAL_DESERT", "DIV-W", "oil", 12, "FAC-WGP", "FAC-TNB", "PL-03"),
    ("FLD-NUW", "Nuwair Field", "BSN-WTM", "WESTERN_BASIN", "DIV-W", "mixed", 12, "FAC-WGP", "FAC-TNB", "PL-04"),
    ("FLD-SIR", "Sirwah Field", "BSN-WTM", "WESTERN_BASIN", "DIV-W", "gas", 12, "FAC-WGP", "FAC-TNB", "PL-04"),
]
FACILITIES = [
    # facility_id, name, type, zone, division
    ("FAC-EGP", "East Gas Plant", "gas_processing_plant", "COASTAL_CORRIDOR", "DIV-E"),
    ("FAC-WGP", "West Gas Plant", "gas_processing_plant", "WESTERN_BASIN", "DIV-W"),
    ("FAC-TSF", "Saffa Crude Terminal", "crude_terminal", "COASTAL_CORRIDOR", "DIV-E"),
    ("FAC-TNB", "Nabk Crude Terminal", "crude_terminal", "WESTERN_BASIN", "DIV-W"),
    ("FAC-STF", "Saffa Tank Farm", "storage_site", "COASTAL_CORRIDOR", "DIV-E"),
    ("FAC-SNB", "Nabk Tank Farm", "storage_site", "WESTERN_BASIN", "DIV-W"),
] + [(f"FAC-{f[0][4:]}-GS", f"{f[1].split()[0]} Gathering Station", "gathering_station", f[3], f[4]) for f in FIELDS]
TRAINS = [  # compressor trains: equipment_id, plant, capacity Mscf/d
    ("EQ-C-201", "FAC-EGP", 72_000.0),
    ("EQ-C-202", "FAC-EGP", 72_000.0),
    ("EQ-C-301", "FAC-WGP", 150_000.0),
]
PIPELINES = [  # segment, from facility, to storage, fields feeding it, nominal loss
    ("PL-01", "FAC-ZAF-GS", "FAC-STF", ["FLD-ZAF"], 0.0015),
    ("PL-02", "FAC-LAY-GS", "FAC-STF", ["FLD-LAY", "FLD-THA"], 0.0020),
    ("PL-03", "FAC-HAD-GS", "FAC-SNB", ["FLD-HAD"], 0.0015),
    ("PL-04", "FAC-NUW-GS", "FAC-SNB", ["FLD-NUW", "FLD-SIR"], 0.0025),
]
CORPORATE_UNITS = [
    ("UNIT-UPS", "Upstream Operations", 255_000),
    ("UNIT-GPR", "Gas Processing", 88_000),
    ("UNIT-LOG", "Logistics & Pipelines", 61_000),
    ("UNIT-COM", "Commercial", 14_000),
    ("UNIT-FIN", "Finance", 12_000),
    ("UNIT-PRC", "Procurement", 9_000),
    ("UNIT-HSE", "Sustainability & HSE", 11_000),
    ("UNIT-DIG", "Digital/Data", 8_000),
]
CP_PREFIX = ["Kestrel", "Falcon Bay", "Harbourline", "Northwind", "Silverdune", "Bluewater", "Cedar Coast", "Amberline",
             "Sandpiper", "Ironwood", "Seaglass", "Brightwell", "Oakridge", "Saltmarsh", "Redcliff", "Moonstone",
             "Duneview", "Copperleaf", "Westhaven", "Starling", "Gullwing", "Tidewater", "Hollowmere", "Riverstone",
             "Ashgrove", "Clearpoint", "Highmoor", "Lanternfield", "Marbleway", "Pinecrest", "Quayside", "Rookwood",
             "Stonebridge", "Thornbury", "Underhill"]
CP_SUFFIX = ["Refining Partners", "Energy Trading", "Petroleum Marketing", "Utilities Co.", "Power & Water",
             "Petrochemicals", "Fuel Supply", "Industrial Gas"]
SUPPLIERS = ["Dunewell Services", "Corrosion Shield Ltd", "Atlas Valve Works", "Mirage Compression Services",
             "Saltflat Chemicals", "Brightline Instrumentation", "Desert Crane Hire", "Harbour Logistics Group",
             "Sentinel Safety Supply", "Palmgrove Catering", "Ironbark Drilling Tools", "Gulfstream Pipe & Fittings",
             "Seawind Electrical", "Canyon Pump Systems", "Opal Testing Labs", "Kiteline IT Services",
             "Sandcastle Facilities", "Pioneer Wireline", "Cobalt Turbine Care", "Meridian Freight"]
PEOPLE = [("Leena Haddad", "VP Eastern Operations"), ("Omar Saeed", "VP Western Operations"),
          ("Rana Khalil", "Head of Gas Processing"), ("Yousef Darwish", "Commercial Director"),
          ("Hala Nasser", "Group Controller"), ("Tariq Mansour", "HSE Manager"),
          ("Maya Fares", "Data Steward, Production"), ("Karim Aziz", "Maintenance Planner")]


@dataclass
class Ctx:
    rng: np.random.Generator
    profile: dict
    tables: dict  # name -> DataFrame (schema-qualified)


# ----------------------------------------------------------------------------------------------- market

def market(ctx: Ctx) -> None:
    rng = ctx.rng
    t = np.arange(N)
    # Gulf Marker Synthetic (GMS) crude benchmark, USD/bbl: mean-reverting walk with a 2026 softening
    target = 80.0 - 6.0 / (1 + np.exp(-(t - day_index(date(2026, 6, 15))) / 25))
    px = np.empty(N)
    px[0] = 83.0
    shocks = rng.normal(0, 0.95, N)
    for i in range(1, N):
        px[i] = px[i - 1] + 0.035 * (target[i] - px[i - 1]) + shocks[i]
    gas = 3.6 + 0.35 * np.sin(2 * np.pi * (t - 200) / 365.25) + np.cumsum(rng.normal(0, 0.012, N))
    gas = np.clip(gas, 2.6, 5.2)
    ctx.tables["market_context.benchmark_price"] = pd.DataFrame({
        "price_date": DAYS.date,
        "benchmark_id": "GMS",
        "benchmark_name": "Gulf Marker Synthetic crude",
        "price_usd_per_bbl": px.round(2),
        "gas_hub_usd_per_mmbtu": gas.round(3),
        "published_at": [datetime.combine(d, datetime.min.time(), timezone.utc) + timedelta(hours=18) for d in DAYS.date],
    })
    # monthly macro series with publication vintages; the May 2026 industrial output figure is revised in August
    rows = []
    mi = np.arange(len(MONTHS))
    series = {
        "IND_OUTPUT_IDX": ("Regional industrial output index (synthetic)", 100 + 0.25 * mi + rng.normal(0, 0.6, len(mi))),
        "POLICY_RATE_PCT": ("Policy interest rate, % (synthetic)", np.round(np.clip(5.25 - 0.06 * np.maximum(mi - 20, 0), 4.0, 5.5), 2)),
        "GAS_DEMAND_IDX": ("Regional gas demand index (synthetic)", 100 + 9 * np.sin(2 * np.pi * (mi - 5) / 12) + 0.2 * mi),
        "COOLING_DEGREE_DAYS": ("Cooling degree days, weather proxy (synthetic)", np.round(np.clip(320 + 260 * np.sin(2 * np.pi * (mi - 3.5) / 12), 20, None))),
    }
    for sid, (name, vals) in series.items():
        for i, m in enumerate(MONTHS):
            pub = (m.end_time + pd.Timedelta(days=15)).date()
            rows.append((sid, name, m.start_time.date(), round(float(vals[i]), 3), pub, f"{sid}-{m}-v1", 1))
            if sid == "IND_OUTPUT_IDX" and str(m) == "2026-05":
                rows.append((sid, name, m.start_time.date(), round(float(vals[i]) - 2.4, 3), date(2026, 8, 20), f"{sid}-{m}-v2", 2))
    ctx.tables["market_context.macro_observation"] = pd.DataFrame(rows, columns=[
        "series_id", "series_name", "observation_month", "value", "published_at", "vintage_id", "vintage_no"])


# ----------------------------------------------------------------------------------------------- assets, production

def assets(ctx: Ctx) -> dict:
    rng = ctx.rng
    wells = []
    for f in FIELDS:
        fid, fname, _, _, div, kind, n, *_ = f
        short = fid[4:]
        n_new = 3 if div == "DIV-E" else 2  # Eastern drills more to hold output flat
        for k in range(n):
            new = k >= n - n_new
            online = START if not new else START + timedelta(days=int(rng.integers(500, 1020)))
            wtype = kind if kind != "mixed" else ("oil" if rng.random() < 0.5 else "mixed")
            wells.append({
                "well_id": f"W-{short}-{k + 1:03d}", "field_id": fid, "well_name": f"{fname.split()[0]} {k + 1}",
                "well_type": wtype, "online_date": online, "is_new": new,
                "lift_method": "ESP" if wtype == "oil" and rng.random() < 0.6 else ("natural_flow" if wtype == "gas" else "gas_lift"),
            })
    ctx.tables["well_ops.well"] = pd.DataFrame([{k: w[k] for k in ("well_id", "field_id", "well_name", "well_type", "lift_method", "online_date")} for w in wells])
    equipment = [(eid, fac, "compressor_train", f"Compressor train {eid[-5:]}", cap) for eid, fac, cap in TRAINS]
    for f in FIELDS:
        gs = f"FAC-{f[0][4:]}-GS"
        equipment += [(f"EQ-P-{f[0][4:]}-{i}", gs, "transfer_pump", f"{f[1].split()[0]} transfer pump {i}", None) for i in (1, 2)]
        equipment += [(f"EQ-S-{f[0][4:]}", gs, "separator", f"{f[1].split()[0]} separator", None)]
    for fac in ("FAC-EGP", "FAC-WGP"):
        equipment += [(f"EQ-T-{fac[4:]}-{i}", fac, "gas_turbine", f"{fac[4:]} gas turbine {i}", None) for i in (1, 2)]
        equipment += [(f"EQ-D-{fac[4:]}", fac, "dehydration_unit", f"{fac[4:]} dehydration unit", None)]
    for fac in ("FAC-STF", "FAC-SNB"):
        equipment += [(f"EQ-K-{fac[4:]}-{i}", fac, "storage_tank", f"{fac[4:]} tank {i}", None) for i in range(1, 5)]
        equipment += [(f"EQ-M-{fac[4:]}", fac, "custody_meter", f"{fac[4:]} custody transfer meter", None)]
    ctx.tables["eam_maint.equipment"] = pd.DataFrame(equipment, columns=["equipment_id", "facility_id", "equipment_class", "equipment_name", "rated_capacity_mscf_d"])
    return {"wells": wells}


def availability(ctx: Ctx) -> dict[str, np.ndarray]:
    """Daily available fraction per compressor train, with the downtime events behind it."""
    rng = ctx.rng
    events = []
    avail = {}
    for eid, fac, _ in TRAINS:
        a = np.ones(N)
        # planned maintenance every spring (4 days)
        for y in (2024, 2025, 2026):
            s = day_index(date(y, 3, 10)) + int(rng.integers(0, 20))
            a[s:s + 4] = 0.0
            events.append((eid, None, fac, s, 4, "planned", "Annual compressor overhaul"))
        # unplanned trips, 1-2 per year, one day each
        for s in rng.choice(np.arange(30, N - 5), size=int(rng.integers(3, 6)), replace=False):
            if a[s] == 1.0:
                a[s] = 0.35
                events.append((eid, None, fac, int(s), 1, "unplanned", "Compressor trip (high discharge temperature)"))
        avail[eid] = a
    # the C-202 story: degraded from 20 Jul 2026, failed 12 Aug - 7 Sep 2026
    a = avail["EQ-C-202"]
    d0, d1, d2 = day_index(date(2026, 7, 20)), day_index(date(2026, 8, 12)), day_index(date(2026, 9, 16))
    a[d0:d1] = np.minimum(a[d0:d1], np.linspace(0.92, 0.70, d1 - d0))
    a[d1:d2] = 0.0
    a[d2:d2 + 10] = np.linspace(0.6, 1.0, 10)
    events.append(("EQ-C-202", None, "FAC-EGP", d1, d2 - d1, "unplanned", "Compressor C-202 bearing failure (high vibration)"))
    ctx.availability_events = events
    return avail


def production(ctx: Ctx, w: dict, avail: dict) -> None:
    rng = ctx.rng
    wells = w["wells"]
    t = np.arange(N)
    month = DAYS.month.values
    oil = {}
    gas_pot = {}
    hours = {}
    status = {}
    well_events = []
    for wl in wells:
        on = day_index(wl["online_date"])
        tt = np.clip(t - on, 0, None) / 365.25
        if wl["well_type"] == "gas":
            qi, d, b = (rng.uniform(8_000, 12_500), rng.uniform(0.10, 0.16), 0.5) if not wl["is_new"] else (rng.uniform(12_000, 15_000), 0.28, 0.8)
            g = qi / (1 + b * d * tt) ** (1 / b)
            o = g * rng.uniform(0.018, 0.028)  # condensate, bbl per Mscf
        else:
            if wl["well_type"] == "oil":
                qi, d, b = (rng.uniform(800, 1500), rng.uniform(0.12, 0.20), 0.6) if not wl["is_new"] else (rng.uniform(1600, 2200), 0.35, 0.8)
                gor = rng.uniform(0.6, 1.1)
            else:
                qi, d, b = (rng.uniform(450, 900), rng.uniform(0.12, 0.18), 0.6) if not wl["is_new"] else (rng.uniform(1000, 1400), 0.32, 0.8)
                gor = rng.uniform(2.2, 3.6)
            o = qi / (1 + b * d * tt) ** (1 / b)
            g = o * gor
        up = np.ones(N)
        st = np.array(["producing"] * N, dtype=object)
        up[:on] = 0.0
        st[:on] = "not_online"
        # small daily outages, summer heat
        up[t >= on] *= np.where(rng.random(N) < 0.04, rng.uniform(0.75, 0.95, N), 1.0)[t >= on]
        up *= np.where(np.isin(month, [6, 7, 8]), 0.985, 1.0)
        # planned workovers every 9-14 months
        s = on + int(rng.integers(60, 330))
        while s < N - 3:
            k = int(rng.integers(2, 5))
            up[s:s + k] = 0.0
            st[s:s + k] = "shut_in_planned"
            well_events.append((None, wl["well_id"], wl["field_id"], s, k, "planned", "Well workover"))
            s += int(rng.integers(270, 430))
        # unplanned failures (ESP more often)
        rate = 3.0 if wl["lift_method"] == "ESP" else 1.4
        for s in np.sort(rng.choice(np.arange(max(on, 1), N - 2), size=int(rng.poisson(rate * 3)), replace=False)) if on < N - 10 else []:
            k = int(rng.integers(1, 6))
            if up[s] == 0:
                continue
            up[s:s + k] = 0.0
            st[s:s + k] = "shut_in_unplanned"
            cause = "ESP failure" if wl["lift_method"] == "ESP" else rng.choice(["Flowline leak", "Wellhead valve fault", "Sand production"])
            well_events.append((None, wl["well_id"], wl["field_id"], int(s), k, "unplanned", cause))
        noise = rng.normal(1.0, 0.02, N)
        oil[wl["well_id"]] = o * up * noise
        gas_pot[wl["well_id"]] = g * up * noise
        hours[wl["well_id"]] = np.round(24 * up, 1)
        status[wl["well_id"]] = st
    # gas constraint at the plants: choke gas wells, flare the remaining excess
    field_of = {wl["well_id"]: wl["field_id"] for wl in wells}
    plant_of_field = {f[0]: f[7] for f in FIELDS}
    gas = {k: v.copy() for k, v in gas_pot.items()}
    oil_out = {k: v.copy() for k, v in oil.items()}
    plant_rows = []
    flare_rows = []
    for plant in ("FAC-EGP", "FAC-WGP"):
        pw = [w_ for w_ in gas if plant_of_field[field_of[w_]] == plant]
        gw = [w_ for w_ in pw if next(x for x in wells if x["well_id"] == w_)["well_type"] == "gas"]
        cap = sum(c * avail[e] for e, f_, c in TRAINS if f_ == plant)
        potential = sum(gas_pot[w_] for w_ in pw)
        excess = np.maximum(potential - cap, 0)
        gas_wells_total = sum(gas_pot[w_] for w_ in gw)
        # gas wells can be choked back, but associated gas comes with the oil: part of the excess is flared
        choke = np.minimum(excess * 0.55, 0.85 * gas_wells_total)
        frac = np.where(gas_wells_total > 0, 1 - choke / np.maximum(gas_wells_total, 1e-9), 1.0)
        for w_ in gw:
            gas[w_] = gas_pot[w_] * frac
            oil_out[w_] = oil[w_] * frac  # condensate follows the choked gas
        inlet_pot = sum(gas[w_] for w_ in pw)
        flare_excess = np.maximum(inlet_pot - cap, 0)
        inlet = inlet_pot - flare_excess
        fuel = inlet * 0.03
        shrink = inlet * 0.04
        routine_flare = inlet * 0.008 + ctx.rng.normal(0, 60, N).clip(-100, 100)
        sales = inlet - fuel - shrink - routine_flare
        avail_hours = sum(24 * avail[e] for e, f_, _ in TRAINS if f_ == plant)
        trains = sum(1 for _, f_, _ in TRAINS if f_ == plant)
        for i in range(N):
            plant_rows.append((DAYS[i].date(), plant, round(inlet[i] / 1000, 3), round(fuel[i] / 1000, 3), round(shrink[i] / 1000, 3),
                               round((routine_flare[i] + flare_excess[i]) / 1000, 3), round(sales[i] / 1000, 3),
                               round(cap[i] / 1000, 3), round(sum(c for e, f_, c in TRAINS if f_ == plant) / 1000, 3),
                               round(avail_hours[i], 2), trains * 24))
            flare_rows.append((DAYS[i].date(), plant, round(routine_flare[i] + flare_excess[i], 1), round(routine_flare[i], 1),
                               round(flare_excess[i], 1), "compressor_constraint" if flare_excess[i] > 1 else "routine"))
    ctx.tables["petro_scada.gas_throughput_daily"] = pd.DataFrame(plant_rows, columns=[
        "flow_date", "facility_id", "inlet_mmscf", "fuel_gas_mmscf", "shrinkage_mmscf", "flared_mmscf", "sales_gas_mmscf",
        "available_capacity_mmscf_d", "nameplate_capacity_mmscf_d", "compressor_available_hours", "compressor_calendar_hours"])
    # field gathering stations flare a little associated gas every day
    for f in FIELDS:
        gs = f"FAC-{f[0][4:]}-GS"
        base = sum(gas[w_] for w_ in gas if field_of[w_] == f[0]) * 0.002
        for i in range(N):
            flare_rows.append((DAYS[i].date(), gs, round(base[i], 1), round(base[i], 1), 0.0, "routine"))
    ctx.tables["env_reporting.flaring_daily"] = pd.DataFrame(flare_rows, columns=[
        "flare_date", "facility_id", "flared_mscf", "routine_flared_mscf", "non_routine_flared_mscf", "flare_reason"])
    # daily well production with availability timestamps: most rows arrive the next morning, some late
    rows = []
    prov_cut = day_index(date(2026, 10, 25))
    for wl in wells:
        wid = wl["well_id"]
        o, g, h, st = oil_out[wid], gas[wid], hours[wid], status[wid]
        late = ctx.rng.random(N) < 0.03
        for i in range(day_index(wl["online_date"]), N):
            d = DAYS[i].date()
            lag = int(ctx.rng.integers(3, 11)) if late[i] else 1
            avail_at = datetime.combine(d + timedelta(days=lag), datetime.min.time(), timezone.utc) + timedelta(hours=3)
            rows.append((wid, wl["field_id"], d, round(max(o[i], 0), 1), round(max(g[i], 0), 1),
                         round(max(o[i], 0) * (0.15 + 0.35 * i / N) * (1 if wl["well_type"] != "gas" else 0.2), 1),
                         h[i], st[i], avail_at, i < prov_cut, "WELL_OPS"))
    ctx.tables["well_ops.production_daily"] = pd.DataFrame(rows, columns=[
        "well_id", "field_id", "prod_date", "oil_bbl", "gas_mscf", "water_bbl", "hours_on", "well_status",
        "data_available_at", "is_finalized", "source_system"])
    ctx.oil = oil_out
    ctx.gas = gas
    ctx.field_of = field_of
    ctx.well_events = well_events
    ctx.plant_sales = {p: None for p in ("FAC-EGP", "FAC-WGP")}


# ----------------------------------------------------------------------------------------------- telemetry

def telemetry(ctx: Ctx, avail: dict) -> None:
    rng = ctx.rng
    step = ctx.profile["sensor_step_h"]
    hours = pd.date_range(datetime(2023, 11, 1, tzinfo=timezone.utc), datetime(2026, 10, 31, 23, tzinfo=timezone.utc), freq=f"{step}h")
    di = ((hours - pd.Timestamp(datetime(2023, 11, 1, tzinfo=timezone.utc))).days).values
    frames = []
    for eid, fac, _ in TRAINS:
        a = avail[eid][np.clip(di, 0, N - 1)]
        running = a > 0.05
        vib = 2.6 + rng.normal(0, 0.18, len(hours))
        if eid == "EQ-C-202":  # rising vibration before the failure
            ramp = (di >= day_index(date(2026, 6, 25))) & (di < day_index(date(2026, 8, 12)))
            vib[ramp] += np.linspace(0, 6.5, ramp.sum())
        temp = 78 + 6 * np.sin(2 * np.pi * (di - 120) / 365.25) + rng.normal(0, 1.2, len(hours))
        pres = 62 + rng.normal(0, 0.8, len(hours))
        vib[~running], pres[~running] = 0.0, 0.0
        df = pd.DataFrame({"reading_time_utc": hours, "equipment_id": eid, "facility_id": fac,
                           "discharge_pressure_bar": pres.round(2), "vibration_mm_s": vib.round(2),
                           "bearing_temp_c": temp.round(1), "run_status": np.where(running, "running", "stopped")})
        if eid == "EQ-C-301":  # telemetry gaps: intervals that were never received (not zero readings)
            gap = np.zeros(len(df), bool)
            for s in (day_index(date(2025, 2, 3)), day_index(date(2026, 4, 17))):
                gap |= (di >= s) & (di < s + 2)
            df = df[~gap]
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df["source_local_time"] = (df["reading_time_utc"] + pd.Timedelta(hours=LOCAL_TZ_OFFSET)).dt.tz_localize(None)
    ctx.tables["petro_scada.sensor_reading"] = df


# ----------------------------------------------------------------------------------------------- maintenance

def maintenance(ctx: Ctx) -> None:
    rng = ctx.rng
    eq = ctx.tables["eam_maint.equipment"]
    events = ctx.availability_events + ctx.well_events
    dt_rows = []
    wo_rows = []
    n = 0

    def wo(asset_eq, asset_well, fac, wtype, prio, due: date, start: date | None, done: date | None, status, hours, cost, sup):
        nonlocal n
        n += 1
        wo_rows.append((f"WO-{n:06d}", asset_eq, asset_well, fac, wtype, prio, due, start, done, status, hours, cost, sup))
        return f"WO-{n:06d}"

    sup_ids = [f"SUP-{i + 1:03d}" for i in range(len(SUPPLIERS))]
    for k, (eid, wid, fac, s, dur, cat, cause) in enumerate(events):
        d0 = DAYS[s].date()
        d1 = d0 + timedelta(days=dur)
        is_comp = eid is not None and eid.startswith("EQ-C")
        cost = (4_800_000.0 if "C-202 bearing" in cause else rng.uniform(40_000, 180_000)) if is_comp else (
            rng.uniform(60_000, 220_000) if cat == "planned" else rng.uniform(25_000, 140_000))
        wtype = "workover" if (wid and cat == "planned") else ("preventive" if cat == "planned" else "corrective")
        wid_ = wo(eid, wid, fac if eid else None, wtype, "P1" if cat == "unplanned" else "P3", d0, d0, d1,
                  "completed", round(rng.uniform(16, 220) * (8 if "C-202" in cause else 1), 1), round(cost, 2),
                  "SUP-004" if is_comp else str(rng.choice(sup_ids)))
        lost_oil = float(ctx.oil[wid][max(s - 3, 0):s].mean() * dur) if wid else 0.0
        dt_rows.append((f"DT-{k + 1:05d}", eid, wid, fac if eid else ctx.field_of.get(wid), d0, d1, round(dur * 24.0, 1), cat, cause, wid_, round(lost_oil, 1)))
    # preventive maintenance: monthly per equipment; the East plant defers C-202 work in 2026
    for _, e in eq.iterrows():
        for m in MONTHS:
            due = (m.start_time + pd.Timedelta(days=int(rng.integers(5, 25)))).date()
            if due > END:
                continue
            defer = e.equipment_id == "EQ-C-202" and date(2026, 3, 1) <= due <= date(2026, 8, 1)
            late_p = 0.45 if (e.facility_id == "FAC-EGP" and due >= date(2026, 1, 1)) else 0.07
            if defer:
                wo(e.equipment_id, None, e.facility_id, "preventive", "P3", due, None, None, "deferred", 0.0, 0.0, None)
                continue
            slip = int(rng.integers(8, 30)) if rng.random() < late_p else int(rng.integers(-3, 6))
            done = due + timedelta(days=slip)
            if done > END:
                wo(e.equipment_id, None, e.facility_id, "preventive", "P3", due, None, None, "open", 0.0, 0.0, None)
            else:
                wo(e.equipment_id, None, e.facility_id, "preventive", "P3", due, done, done, "completed",
                   round(rng.uniform(4, 30), 1), round(rng.uniform(2_000, 18_000), 2), str(rng.choice(sup_ids)))
    # inspections spread over the window
    for _ in range(1500):
        e = eq.iloc[int(rng.integers(0, len(eq)))]
        due = DAYS[int(rng.integers(0, N))].date()
        done = due + timedelta(days=int(rng.integers(0, 10)))
        st = "completed" if done <= END else "open"
        wo(e.equipment_id, None, e.facility_id, "inspection", "P4", due, done if st == "completed" else None,
           done if st == "completed" else None, st, round(rng.uniform(1, 6), 1), round(rng.uniform(300, 2_500), 2), None)
    ctx.tables["eam_maint.maintenance_work_order"] = pd.DataFrame(wo_rows, columns=[
        "work_order_id", "equipment_id", "well_id", "facility_id", "work_type", "priority", "due_date", "start_date",
        "completed_date", "status", "labor_hours", "cost_usd", "supplier_id"])
    ctx.tables["eam_maint.downtime_event"] = pd.DataFrame(dt_rows, columns=[
        "downtime_id", "equipment_id", "well_id", "location_id", "start_date", "end_date", "duration_hours",
        "downtime_category", "cause", "work_order_id", "lost_oil_bbl_estimate"])


# ----------------------------------------------------------------------------------------------- logistics, commercial

def logistics_and_sales(ctx: Ctx) -> None:
    rng = ctx.rng
    field_oil = {f[0]: sum(v for k, v in ctx.oil.items() if ctx.field_of[k] == f[0]) for f in FIELDS}
    transfers = []
    storage_in = {"FAC-STF": np.zeros(N), "FAC-SNB": np.zeros(N)}
    for seg, src, dst, fields, loss in PIPELINES:
        shipped = sum(field_oil[f] for f in fields)
        lost = shipped * (loss + rng.normal(0, 0.0004, N).clip(-0.0008, 0.0008))
        recv = shipped - lost
        storage_in[dst] += recv
        for i in range(N):
            transfers.append((f"TR-{seg}-{i + 1:05d}", seg, DAYS[i].date(), round(shipped[i], 1), round(recv[i], 1), round(lost[i], 1)))
    ctx.tables["logistics_tms.pipeline_transfer"] = pd.DataFrame(transfers, columns=[
        "transfer_id", "segment_id", "transfer_date", "shipped_bbl", "received_bbl", "measured_loss_bbl"])
    ctx.tables["logistics_tms.pipeline_segment"] = pd.DataFrame(
        [(s, a, b, ",".join(f), round(nominal * 100, 3)) for s, a, b, f, nominal in PIPELINES],
        columns=["segment_id", "from_facility_id", "to_facility_id", "feeding_fields", "nominal_loss_pct"])
    # counterparties, contracts
    cps = []
    for i in range(35):
        name = f"{CP_PREFIX[i]} {CP_SUFFIX[i % len(CP_SUFFIX)]}"
        kind = "refiner" if "Refining" in name or "Petroleum" in name or "Trading" in name else "domestic_gas_buyer"
        ccy = "USD" if kind == "refiner" else ["AED", "SAR", "OMR", "USD"][i % 4]
        cps.append((f"CP-{i + 1:03d}", name, kind, ccy, f"ar.{CP_PREFIX[i].lower().replace(' ', '')}@demo.example"))
    ctx.tables["crm_contracts.counterparty"] = pd.DataFrame(cps, columns=["counterparty_id", "counterparty_name", "counterparty_type", "billing_currency", "billing_contact_email"])
    refiners = [c for c in cps if c[2] == "refiner"]
    gas_buyers = [c for c in cps if c[2] == "domestic_gas_buyer"]
    contracts = [
        ("CT-0007", refiners[0][0], "crude_term", "FAC-TSF", "USD", -0.80, date(2023, 1, 1), date(2026, 7, 31), "GMS"),
        ("CT-0031", refiners[0][0], "crude_term", "FAC-TSF", "USD", -4.20, date(2026, 8, 1), date(2028, 7, 31), "GMS"),
        ("CT-0012", refiners[1][0], "crude_term", "FAC-TNB", "USD", -1.10, date(2023, 1, 1), date(2027, 12, 31), "GMS"),
    ]
    for j, c in enumerate(refiners[2:8]):
        contracts.append((f"CT-{40 + j:04d}", c[0], "crude_spot", "FAC-TSF" if j % 2 == 0 else "FAC-TNB", "USD", round(float(rng.uniform(-1.6, 0.4)), 2), date(2023, 1, 1), date(2027, 12, 31), "GMS"))
    for j, c in enumerate(gas_buyers[:10]):
        contracts.append((f"CT-{60 + j:04d}", c[0], "gas_sales", "FAC-EGP" if j < 5 else "FAC-WGP", c[3], round(float(rng.uniform(-0.25, 0.35)), 3), date(2023, 1, 1), date(2027, 12, 31), "GAS_HUB"))
    ctx.tables["crm_contracts.contract"] = pd.DataFrame(contracts, columns=[
        "contract_id", "counterparty_id", "contract_type", "delivery_facility_id", "contract_currency",
        "price_differential", "effective_from", "effective_to", "price_benchmark"])
    # FX: effective-dated monthly rates (pegged currencies), USD per unit and unit per USD
    fx = []
    for m in MONTHS:
        for ccy, per_usd in (("AED", 3.6725), ("SAR", 3.75), ("OMR", 0.3845), ("USD", 1.0)):
            fx.append((ccy, m.start_time.date(), m.end_time.date(), per_usd, round(1 / per_usd, 8)))
    ctx.tables["erp_finance.fx_rate"] = pd.DataFrame(fx, columns=["currency", "effective_from", "effective_to", "units_per_usd", "usd_per_unit"])
    per_usd = {"AED": 3.6725, "SAR": 3.75, "OMR": 0.3845, "USD": 1.0}
    bench = ctx.tables["market_context.benchmark_price"]
    px = bench["price_usd_per_bbl"].values
    gas_hub = bench["gas_hub_usd_per_mmbtu"].values
    # storage and cargoes
    storage_rows, cargo_rows, inv_rows = [], [], []
    cargo_n, inv_n = 0, 0
    terminal_of = {"FAC-STF": "FAC-TSF", "FAC-SNB": "FAC-TNB"}
    term_spot = {t_: [c for c in contracts if c[2] == "crude_spot" and c[3] == t_] for t_ in ("FAC-TSF", "FAC-TNB")}
    for st_, recv in storage_in.items():
        inv = 420_000.0
        pending = []  # (scheduled_day, loaded_day, cargo_id, delay)
        term = terminal_of[st_]
        first = 3 if st_ == "FAC-STF" else 5
        for i in range(N):
            opening = inv
            dispatched = 0.0
            # lifting programme: one cargo nominated every 7 days per terminal
            if i >= first and (i - first) % 7 == 0:
                delay = int(rng.choice([0, 0, 0, 1, 1, 2, 3, 6], p=[.35, .15, .1, .15, .1, .07, .05, .03]))
                if DAYS[i].month in (1, 2, 3) and rng.random() < 0.25:
                    delay += int(rng.integers(2, 5))  # winter shamal
                cargo_n += 1
                pending.append((i, i + delay, f"CG-{cargo_n:05d}", delay))
            for p in [p for p in pending if p[1] == i]:
                pending.remove(p)
                vol = max(inv - 180_000.0, 0.0) * float(rng.uniform(0.97, 1.0))
                if vol < 50_000:
                    continue
                dispatched += vol
                inv -= vol
                d = DAYS[i].date()
                if term == "FAC-TSF" and rng.random() < 0.75:
                    ct = next(c for c in contracts if c[0] == ("CT-0007" if d < date(2026, 8, 1) else "CT-0031"))
                elif term == "FAC-TNB" and rng.random() < 0.55:
                    ct = next(c for c in contracts if c[0] == "CT-0012")
                else:
                    ct = term_spot[term][int(rng.integers(0, len(term_spot[term])))]
                lo, hi = max(i - 2, 0), min(i + 3, N)
                price = float(px[lo:hi].mean()) + ct[5]
                cargo_rows.append((p[2], term, st_, ct[1], ct[0], DAYS[p[0]].date(), d, p[3], round(vol, 1), "crude_oil"))
                inv_n += 1
                inv_rows.append((f"INV-{inv_n:06d}", p[2], ct[0], ct[1], "crude_oil", term, d + timedelta(days=2), d.replace(day=1),
                                 round(vol, 1), "bbl", round(price, 4), "USD", round(vol * price, 2), 1.0, round(vol * price, 2)))
            inv = opening
            lost = opening * 0.00002
            inv = opening + recv[i] - dispatched - lost
            storage_rows.append((st_, DAYS[i].date(), round(opening, 1), round(recv[i], 1), round(dispatched, 1), round(lost, 1), round(inv, 1)))
    ctx.tables["logistics_tms.storage_inventory_daily"] = pd.DataFrame(storage_rows, columns=[
        "facility_id", "inventory_date", "opening_bbl", "receipts_bbl", "dispatched_bbl", "losses_bbl", "closing_bbl"])
    ctx.tables["logistics_tms.cargo"] = pd.DataFrame(cargo_rows, columns=[
        "cargo_id", "terminal_id", "storage_facility_id", "counterparty_id", "contract_id", "scheduled_load_date",
        "loaded_date", "delay_days", "volume_bbl", "product"])
    # gas invoices: monthly per gas contract, plant sales split across its contracts
    tp = ctx.tables["petro_scada.gas_throughput_daily"].copy()
    tp["month"] = pd.to_datetime(tp["flow_date"]).dt.to_period("M")
    tp["hub"] = np.tile(gas_hub, 2)[: len(tp)] if len(tp) == 2 * N else 0
    gas_ct = [c for c in contracts if c[2] == "gas_sales"]
    for (plant, m), g in tp.groupby(["facility_id", "month"]):
        cts = [c for c in gas_ct if c[3] == plant]
        mm = float(g["sales_gas_mmscf"].sum())
        hub = float(g["hub"].mean())
        shares = np.array([0.32, 0.24, 0.18, 0.14, 0.12])[: len(cts)]
        shares = shares / shares.sum()
        for c, sh in zip(cts, shares):
            mmbtu = mm * 1000 * MMBTU_PER_MSCF * sh
            usd_price = hub + c[5]
            ccy = c[4]
            local_price = usd_price * per_usd[ccy]
            amt_local = mmbtu * local_price
            inv_n += 1
            d = m.end_time.date() + timedelta(days=5)
            inv_rows.append((f"INV-{inv_n:06d}", None, c[0], c[1], "sales_gas", plant, d, m.start_time.date(), round(mmbtu, 1), "MMBtu",
                             round(local_price, 4), ccy, round(amt_local, 2), round(1 / per_usd[ccy], 8), round(amt_local / per_usd[ccy], 2)))
    ctx.tables["erp_finance.commercial_invoice"] = pd.DataFrame(inv_rows, columns=[
        "invoice_id", "cargo_id", "contract_id", "counterparty_id", "product", "facility_id", "invoice_date",
        "revenue_month", "quantity", "quantity_unit", "unit_price_local", "currency", "amount_local", "fx_usd_per_unit", "amount_usd"])
    ctx.storage_in = storage_in


def finance(ctx: Ctx) -> None:
    rng = ctx.rng
    inv = ctx.tables["erp_finance.commercial_invoice"]
    pt = ctx.tables["logistics_tms.pipeline_transfer"].copy()
    pt["month"] = pd.to_datetime(pt["transfer_date"]).dt.to_period("M")
    seg_fields = {s: f for s, _, _, f, _ in PIPELINES}
    seg_dst = {s: d for s, _, d, _, _ in PIPELINES}
    term_of_storage = {"FAC-STF": "FAC-TSF", "FAC-SNB": "FAC-TNB"}
    # oil delivered per field per month (pro-rata within shared pipelines by field production)
    prod = ctx.tables["well_ops.production_daily"]
    prod_m = prod.assign(month=pd.to_datetime(prod["prod_date"]).dt.to_period("M")).groupby(["field_id", "month"]).agg(
        oil=("oil_bbl", "sum"), gas=("gas_mscf", "sum")).reset_index()
    alloc = []
    oil_inv = inv[inv["product"] == "crude_oil"].assign(month=lambda d: pd.to_datetime(d["revenue_month"]).dt.to_period("M"))
    gas_inv = inv[inv["product"] == "sales_gas"].assign(month=lambda d: pd.to_datetime(d["revenue_month"]).dt.to_period("M"))
    for m in MONTHS:
        for storage, term in term_of_storage.items():
            fields = [f for s, fs in seg_fields.items() if seg_dst[s] == storage for f in fs]
            vols = prod_m[(prod_m["month"] == m) & prod_m["field_id"].isin(fields)].set_index("field_id")["oil"]
            rev = float(oil_inv[(oil_inv["month"] == m) & (oil_inv["facility_id"] == term)]["amount_usd"].sum())
            sold = float(oil_inv[(oil_inv["month"] == m) & (oil_inv["facility_id"] == term)]["quantity"].sum())
            tot = float(vols.sum())
            for f, v in vols.items():
                alloc.append((m.start_time.date(), f, "crude_oil", round(sold * v / tot, 1) if tot else 0.0, "bbl", round(rev * v / tot, 2) if tot else 0.0, "pro-rata to field oil delivered into the terminal's tanks"))
        for plant in ("FAC-EGP", "FAC-WGP"):
            fields = [f[0] for f in FIELDS if f[7] == plant]
            vols = prod_m[(prod_m["month"] == m) & prod_m["field_id"].isin(fields)].set_index("field_id")["gas"]
            g = gas_inv[(gas_inv["month"] == m) & (gas_inv["facility_id"] == plant)]
            rev, q = float(g["amount_usd"].sum()), float(g["quantity"].sum())
            tot = float(vols.sum())
            for f, v in vols.items():
                alloc.append((m.start_time.date(), f, "sales_gas", round(q * v / tot, 1) if tot else 0.0, "MMBtu", round(rev * v / tot, 2) if tot else 0.0, "pro-rata to field gas delivered to the plant inlet"))
    ctx.tables["erp_finance.revenue_allocation_monthly"] = pd.DataFrame(alloc, columns=[
        "revenue_month", "field_id", "product", "allocated_quantity", "quantity_unit", "allocated_revenue_usd", "allocation_method"])
    # operating costs per field and plant per month
    wo = ctx.tables["eam_maint.maintenance_work_order"].copy()
    wo = wo[wo["completed_date"].notna()]
    wo["month"] = pd.to_datetime(wo["completed_date"]).dt.to_period("M")
    eq = ctx.tables["eam_maint.equipment"].set_index("equipment_id")["facility_id"]
    wo["facility"] = wo["facility_id"].fillna(wo["equipment_id"].map(eq))
    wo["field"] = wo["well_id"].map(lambda w_: ctx.field_of.get(w_) if isinstance(w_, str) else None)
    gs_field = {f"FAC-{f[0][4:]}-GS": f[0] for f in FIELDS}
    wo["cost_center"] = wo["field"].fillna(wo["facility"].map(lambda x: gs_field.get(x, x)))
    maint = wo.groupby(["cost_center", "month"])["cost_usd"].sum()
    costs = []
    for m in MONTHS:
        for f in FIELDS:
            v = prod_m[(prod_m["month"] == m) & (prod_m["field_id"] == f[0])]
            oil_b = float(v["oil"].sum()) if len(v) else 0.0
            gas_m = float(v["gas"].sum()) if len(v) else 0.0
            boe = oil_b + gas_m / BOE_MSCF
            chem_mult = 1.6 if (f[4] == "DIV-E" and m >= pd.Period("2026-08", "M")) else 1.0
            items = {
                "lifting_opex": 950_000 + 3.1 * boe,
                "chemicals": (0.42 * boe) * chem_mult,
                "power_fuel": 0.55 * boe,
                "transport_tariff": 0.9 * oil_b,
                "maintenance": float(maint.get((f[0], m), 0.0)),
                "g_and_a_allocation": 310_000.0,
            }
            for cat, amt in items.items():
                costs.append((m.start_time.date(), f[0], f[4], cat, round(amt * float(rng.normal(1.0, 0.015)), 2)))
        for plant, div in (("FAC-EGP", "DIV-E"), ("FAC-WGP", "DIV-W")):
            items = {"processing_opex": 2_350_000.0, "maintenance": float(maint.get((plant, m), 0.0)), "power_fuel": 410_000.0}
            for cat, amt in items.items():
                costs.append((m.start_time.date(), plant, div, cat, round(amt * float(rng.normal(1.0, 0.015)), 2)))
    ctx.tables["erp_finance.operating_cost_monthly"] = pd.DataFrame(costs, columns=["cost_month", "cost_center_id", "division_id", "cost_category", "amount_usd"])
    # suppliers and purchase orders
    ctx.tables["erp_finance.supplier"] = pd.DataFrame(
        [(f"SUP-{i + 1:03d}", s, ["USD", "AED", "SAR", "OMR"][i % 4], f"orders.{s.split()[0].lower()}@demo.example") for i, s in enumerate(SUPPLIERS)],
        columns=["supplier_id", "supplier_name", "default_currency", "order_contact_email"])
    per_usd = {"AED": 3.6725, "SAR": 3.75, "OMR": 0.3845, "USD": 1.0}
    pos = []
    k = 0
    for m in MONTHS:
        for _ in range(ctx.profile["po_per_month"]):
            k += 1
            si = int(rng.integers(0, len(SUPPLIERS)))
            sid = f"SUP-{si + 1:03d}"
            ccy = ["USD", "AED", "SAR", "OMR"][si % 4]
            od = (m.start_time + pd.Timedelta(days=int(rng.integers(0, 28)))).date()
            lead = int(rng.integers(7, 45))
            prom = od + timedelta(days=lead)
            slip_p = 0.45 if (sid == "SUP-004" and m >= pd.Period("2026-03", "M")) else 0.12
            slip = int(rng.integers(5, 25)) if rng.random() < slip_p else int(rng.integers(-3, 3))
            delv = prom + timedelta(days=slip)
            usd = float(np.exp(rng.normal(9.6, 1.0)))
            pos.append((f"PO-{k:06d}", sid, rng.choice(["spares", "chemicals", "services", "logistics", "safety_equipment", "it"]),
                        od, prom, delv if delv <= END else None, ccy, round(usd * per_usd[ccy], 2), round(usd, 2)))
    ctx.tables["erp_finance.procurement_order"] = pd.DataFrame(pos, columns=[
        "po_id", "supplier_id", "category", "order_date", "promised_date", "delivered_date", "currency", "amount_local", "amount_usd"])


def hse_and_emissions(ctx: Ctx) -> None:
    rng = ctx.rng
    hours, events = [], []
    k = 0
    locs = [f[0] for f in FIELDS] + ["FAC-EGP", "FAC-WGP", "FAC-TSF", "FAC-TNB"]
    for m in MONTHS:
        total = 0.0
        for uid, _, base in CORPORATE_UNITS:
            h = base * float(rng.normal(1.0, 0.03)) * (1.25 if (uid == "UNIT-GPR" and str(m) in ("2026-08", "2026-09")) else 1.0)
            total += h
            hours.append((m.start_time.date(), uid, round(h, 0)))
        lam = total / 1e6 * 0.75
        n_rec = int(rng.poisson(lam * (1.6 if str(m) in ("2026-08", "2026-09") else 1.0)))
        for typ, cnt in (("recordable_injury", n_rec), ("lost_time_injury", int(rng.poisson(0.08))),
                         ("near_miss", int(rng.poisson(ctx.profile["near_miss_per_month"]))), ("first_aid", int(rng.poisson(6))),
                         ("process_safety_event", int(rng.poisson(0.15)))):
            for _ in range(cnt):
                k += 1
                d = (m.start_time + pd.Timedelta(days=int(rng.integers(0, m.days_in_month)))).date()
                unit = rng.choice([u[0] for u in CORPORATE_UNITS[:3]], p=[0.6, 0.25, 0.15])
                events.append((f"HSE-{k:05d}", d, typ, str(rng.choice(locs)), unit,
                               {"recordable_injury": "medium", "lost_time_injury": "high", "process_safety_event": "high"}.get(typ, "low")))
    ctx.tables["hse_portal.worked_hours"] = pd.DataFrame(hours, columns=["hours_month", "unit_id", "worked_hours"])
    ctx.tables["hse_portal.safety_event"] = pd.DataFrame(events, columns=["event_id", "event_date", "event_type", "location_id", "unit_id", "severity"])
    fl = ctx.tables["env_reporting.flaring_daily"].copy()
    fl["month"] = pd.to_datetime(fl["flare_date"]).dt.to_period("M")
    tp = ctx.tables["petro_scada.gas_throughput_daily"].copy()
    tp["month"] = pd.to_datetime(tp["flow_date"]).dt.to_period("M")
    prod = ctx.tables["well_ops.production_daily"]
    pm = prod.assign(month=pd.to_datetime(prod["prod_date"]).dt.to_period("M")).groupby(["field_id", "month"])["oil_bbl"].sum()
    rows = []
    for (fac, m), g in fl.groupby(["facility_id", "month"]):
        rows.append((m.start_time.date(), fac, "flaring", round(float(g["flared_mscf"].sum()) * 0.0545, 2), "flared Mscf x 0.0545 tCO2e/Mscf (illustrative factor)"))
    for (fac, m), g in tp.groupby(["facility_id", "month"]):
        rows.append((m.start_time.date(), fac, "fuel_combustion", round(float(g["fuel_gas_mmscf"].sum()) * 1000 * 0.0546, 2), "fuel gas Mscf x 0.0546 tCO2e/Mscf (illustrative factor)"))
    for (f, m), v in pm.items():
        rows.append((m.start_time.date(), f"FAC-{f[4:]}-GS", "power_generation", round(float(v) * 0.0042, 2), "oil bbl x 0.0042 tCO2e/bbl site power (illustrative factor)"))
    ctx.tables["env_reporting.emission_estimate"] = pd.DataFrame(rows, columns=["emission_month", "facility_id", "emission_source", "tco2e", "method_note"])


def dims(ctx: Ctx) -> None:
    ctx.tables["well_ops.zone"] = pd.DataFrame(ZONES, columns=["zone_code", "zone_name"])
    ctx.tables["well_ops.division"] = pd.DataFrame(DIVISIONS, columns=["division_id", "division_name"])
    ctx.tables["well_ops.basin"] = pd.DataFrame(BASINS, columns=["basin_id", "basin_name"])
    ctx.tables["well_ops.field"] = pd.DataFrame([(f[0], f[1], f[2], f[3], f[4], f[5], f[7], f[8]) for f in FIELDS],
                                                columns=["field_id", "field_name", "basin_id", "zone_code", "division_id", "field_type", "gas_plant_id", "crude_terminal_id"])
    ctx.tables["eam_maint.facility"] = pd.DataFrame(FACILITIES, columns=["facility_id", "facility_name", "facility_type", "zone_code", "division_id"])
    ctx.tables["hse_portal.corporate_unit"] = pd.DataFrame([(u, n) for u, n, _ in CORPORATE_UNITS], columns=["unit_id", "unit_name"])


# ----------------------------------------------------------------------------------------------- support operations
# Business-support series a forecasting team can use in any organisation: site power, fleet diesel, workforce hours,
# IT service tickets, spare-part demand and customer gas nominations. Their own random stream (SEED + 101) and a longer
# history (five years, from Nov 2021), so the production, commercial and HSE story above is unchanged. Each has a trend,
# an annual season and noise, as real support data does.

EXT_START = date(2021, 11, 1)
EXT_DAYS = pd.date_range(EXT_START, END, freq="D")


def _season(days: pd.DatetimeIndex, peak_doy: int, amp: float) -> np.ndarray:
    return 1 + amp * np.cos(2 * np.pi * (days.dayofyear.to_numpy() - peak_doy) / 365.25)


def _growth(days: pd.DatetimeIndex, per_year: float) -> np.ndarray:
    return (1 + per_year) ** ((days - pd.Timestamp(EXT_START)).days.to_numpy() / 365.25)


def _ar_noise(rng: np.random.Generator, n: int, sd: float, phi: float = 0.7) -> np.ndarray:
    """Smooth noise (yesterday carries over), as weather and operations do."""
    e = rng.normal(0, sd, n)
    out = np.empty(n)
    out[0] = e[0]
    for i in range(1, n):
        out[i] = phi * out[i - 1] + e[i]
    return out


def support_operations(ctx: Ctx) -> None:
    """Drivers first (weather, SAP-like plant output, maintenance orders, headcount, IT changes), then the support
    series as functions of them, so a model can learn what drives each one and a person can see it (X against Y)."""
    rng = np.random.default_rng(SEED + 101)
    d = EXT_DAYS
    n = len(d)
    years = (d - pd.Timestamp(EXT_START)).days.to_numpy() / 365.25
    doy = d.dayofyear.to_numpy()
    weekend = np.isin(d.dayofweek.to_numpy(), (4, 5))  # Friday and Saturday
    month_idx = d.to_period("M")
    # --- drivers -----------------------------------------------------------------------------------------------
    # weather (WEATHER_SERVICE): a hot Gulf summer, a little warmer every year, with spells of heat
    weather, temp_by_fac = [], {}
    for fid, _, ftype, _, _ in FACILITIES:
        coast = 0.0 if "COAST" in fid or ftype == "crude_terminal" else 1.5
        mean_t = 31 + coast + 9.5 * np.cos(2 * np.pi * (doy - 205) / 365.25) + 0.06 * years + _ar_noise(rng, n, 0.9)
        temp_by_fac[fid] = mean_t
        weather.append(pd.DataFrame({"facility_id": fid, "weather_date": d.date, "mean_temp_c": np.round(mean_t, 1),
                                     "max_temp_c": np.round(mean_t + rng.uniform(5, 8, n), 1),
                                     "humidity_pct": np.round(np.clip(55 - 0.8 * (mean_t - 31) + rng.normal(0, 6, n), 10, 95), 0)}))
    ctx.tables["weather_service.site_weather_daily"] = pd.concat(weather, ignore_index=True)
    # plant output (SAP PP): growth, planned shutdowns and random trips
    out_by_plant, pp = {}, []
    for plant, base in (("FAC-EGP", 62.0), ("FAC-WGP", 88.0)):
        lvl = base * (1 + 0.035 * years) * (1 + _ar_noise(rng, n, 0.012, 0.85))
        trips = rng.random(n) < 0.012
        for i in np.where(trips)[0]:
            lvl[i:i + int(rng.integers(2, 9))] *= rng.uniform(0.45, 0.8)
        for yr in range(2022, 2027):  # a planned two-week shutdown each spring
            s0 = (pd.Timestamp(f"{yr}-03-08") - pd.Timestamp(EXT_START)).days + (5 if plant == "FAC-WGP" else 0)
            if 0 <= s0 < n:
                lvl[s0:s0 + 14] *= 0.35
        out_by_plant[plant] = lvl
        pp.append(pd.DataFrame({"plant_id": plant, "output_date": d.date, "processed_kboe": np.round(lvl, 2)}))
    ctx.tables["sap_pp.plant_output_daily"] = pd.concat(pp, ignore_index=True)
    # maintenance orders (SAP PM): preventive follows the plan and the turnarounds; corrective comes in bursts and with heat
    hot = np.mean([temp_by_fac[f] for f in temp_by_fac], axis=0)
    prev_lam = 9.0 * (1 + 0.04 * years) * (1 + 0.9 * np.isin(d.month.to_numpy(), (10, 11)) + 0.5 * np.isin(d.month.to_numpy(), (3, 4)))
    burst = np.clip(_ar_noise(rng, n, 0.35, 0.93), -0.5, 2.0)
    corr_lam = 6.0 * (1 + 0.05 * years) * (1 + 0.045 * np.clip(hot - 31, 0, None)) * (1 + burst)
    prev_n = rng.poisson(np.where(weekend, prev_lam * 0.3, prev_lam))
    corr_n = rng.poisson(np.clip(np.where(weekend, corr_lam * 0.6, corr_lam), 0.1, None))
    classes = ["Pumps", "Compressors", "Valves", "Electrical", "Instrumentation", "Vehicles"]
    units = [u[0] for u in CORPORATE_UNITS[:3]]
    orders, k = [], 0
    for i, day in enumerate(d.date):
        for kind, cnt, hrs in (("Preventive", prev_n[i], 6.0), ("Corrective", corr_n[i], 14.0)):
            for _ in range(int(cnt)):
                k += 1
                planned = round(float(rng.gamma(2.0, hrs / 2)), 1)
                actual = round(planned * float(rng.lognormal(0.05 if kind == "Preventive" else 0.25, 0.3)), 1)
                orders.append((f"MO-{k:07d}", day, kind, str(rng.choice(classes)), str(rng.choice(units, p=[0.6, 0.28, 0.12])),
                               planned, actual, round(actual * float(rng.uniform(85, 140)) + float(rng.gamma(2, 250)), 2)))
    mo = pd.DataFrame(orders, columns=["order_id", "created_on", "order_type", "equipment_class", "unit_id", "planned_hours",
                                       "actual_hours", "cost_usd"])
    ctx.tables["sap_pm.maintenance_order"] = mo
    # headcount (SAP HCM): hiring waves and open positions
    months = pd.period_range(EXT_START, END, freq="M")
    hcm, head_by_m, open_by_m = [], {}, {}
    for uid, _, hours in CORPORATE_UNITS:
        head = hours / 168.0
        openp = max(1.0, head * 0.04)
        for m in months:
            if rng.random() < 0.12:  # a hiring wave
                head *= 1 + float(rng.uniform(0.02, 0.06))
                openp = max(0.0, openp - float(rng.uniform(1, 4)))
            head *= 1 + float(rng.normal(0.0015, 0.004))
            openp = max(0.0, openp + float(rng.normal(0.4, 1.2)))
            hcm.append((m.start_time.date(), uid, round(head), round(openp), round(head * float(rng.uniform(0.12, 0.2)))))
            head_by_m[(uid, m)] = head
            open_by_m[(uid, m)] = openp
    ctx.tables["sap_hcm.headcount_monthly"] = pd.DataFrame(hcm, columns=["headcount_month", "unit_id", "headcount", "open_positions", "contractors"])
    # IT changes: go-lives of systems, each followed by a wave of tickets
    systems = ["ERP finance", "Maintenance planning", "Historian", "HR self-service", "Laboratory", "Document management", "Field mobility"]
    changes, k = [], 0
    golive_effect = np.zeros(n)
    for i in range(n):
        if rng.random() < 0.05 and not weekend[i]:
            k += 1
            users = int(rng.integers(40, 900))
            changes.append((f"CHG-{k:04d}", d[i].date(), str(rng.choice(systems)), users))
            golive_effect[i:i + 15] += users / 25 * np.exp(-np.arange(min(15, n - i)) / 4)
    ctx.tables["it_service.system_change"] = pd.DataFrame(changes, columns=["change_id", "go_live_date", "system", "users_affected"])
    # --- targets, from the drivers ------------------------------------------------------------------------------
    # 1. site power: cooling load rises with temperature; plants also draw with their output
    base = {"gas_processing_plant": 300.0, "crude_terminal": 115.0, "storage_site": 52.0, "gathering_station": 80.0}
    rows = []
    for fid, _, ftype, _, _ in FACILITIES:
        b = base[ftype] * float(rng.uniform(0.85, 1.15))
        t = temp_by_fac[fid]
        load = b * (1 + 0.026 * (t - 31))
        if fid in out_by_plant:
            load = load + 1.6 * out_by_plant[fid]
        mwh = load * (1 + 0.015 * years) * np.where(weekend & (ftype != "gas_processing_plant"), 0.95, 1.0) * rng.normal(1.0, 0.02, n)
        rows.append(pd.DataFrame({"facility_id": fid, "power_date": d.date, "consumed_mwh": np.round(mwh, 2),
                                  "peak_demand_mw": np.round(mwh / 24 * rng.uniform(1.15, 1.3, n), 2)}))
    ctx.tables["utilities.site_power_daily"] = pd.concat(rows, ignore_index=True)
    # 2. fleet diesel: trips to work orders in the field, a little more in the cool season
    orders_day = prev_n + corr_n
    rows = []
    for dep, b, share in (("DEP-EAST", 5200.0, 0.45), ("DEP-WEST", 4300.0, 0.4), ("DEP-COAST", 2300.0, 0.15)):
        lit = (b + 260.0 * share * orders_day) * (1 + 0.06 * np.cos(2 * np.pi * (doy - 15) / 365.25)) * np.where(weekend, 0.6, 1.0) * rng.normal(1.0, 0.04, n)
        rows.append(pd.DataFrame({"depot_id": dep, "issue_date": d.date, "diesel_litres": np.round(lit, 0),
                                  "vehicles_fueled": np.maximum(1, np.round(lit / rng.uniform(140, 170, n))).astype(int)}))
    ctx.tables["fleet_ops.fuel_issue_daily"] = pd.concat(rows, ignore_index=True)
    # 3. overtime: corrective work and unfilled positions; regular hours follow headcount
    mo_m = mo.assign(m=pd.to_datetime(mo["created_on"]).dt.to_period("M"))
    corr_hours = mo_m[mo_m["order_type"] == "Corrective"].groupby(["unit_id", "m"])["actual_hours"].sum()
    rows = []
    for uid, _, _ in CORPORATE_UNITS:
        for m in months:
            head = head_by_m[(uid, m)]
            regular = head * 168.0 * float(rng.normal(1.0, 0.012))
            ot = regular * 0.025 + 0.55 * float(corr_hours.get((uid, m), 0.0)) + 14.0 * open_by_m[(uid, m)]
            rows.append((m.start_time.date(), uid, round(head), round(regular, 0), round(ot * float(rng.normal(1.0, 0.05)), 0)))
    ctx.tables["hr_workforce.timesheet_monthly"] = pd.DataFrame(rows, columns=["timesheet_month", "unit_id", "headcount", "regular_hours", "overtime_hours"])
    # 4. IT tickets: more people make more tickets; every go-live brings a wave
    total_head = np.array([sum(head_by_m[(u[0], p)] for u in CORPORATE_UNITS) for p in month_idx])
    lam = (total_head / 45.0 + golive_effect) * np.where(weekend, 0.3, 1.0)
    cnt = rng.poisson(lam)
    cats = ["access", "hardware", "network", "application", "data_request", "security"]
    unit_ids = [u[0] for u in CORPORATE_UNITS]
    rows, k = [], 0
    for day, c in zip(d.date, cnt):
        for _ in range(int(c)):
            k += 1
            rows.append((f"TCK-{k:06d}", day, str(rng.choice(cats, p=[0.3, 0.15, 0.12, 0.28, 0.1, 0.05])),
                         str(rng.choice(["low", "medium", "high", "critical"], p=[0.45, 0.38, 0.14, 0.03])), str(rng.choice(unit_ids))))
    ctx.tables["it_service.service_ticket"] = pd.DataFrame(rows, columns=["ticket_id", "opened_date", "category", "priority", "unit_id"])
    # 5. spare parts: issued for the maintenance orders (corrective work needs more and dearer parts)
    lam = 3.0 + 0.9 * prev_n + 2.2 * corr_n
    cnt = rng.poisson(lam)
    parts = [("rotating", 2_400.0), ("static", 900.0), ("electrical", 650.0), ("instrumentation", 480.0), ("consumable", 85.0)]
    rows, k = [], 0
    for day, c in zip(d.date, cnt):
        for _ in range(int(c)):
            k += 1
            ci = int(rng.choice(len(parts), p=[0.12, 0.18, 0.2, 0.2, 0.3]))
            q = int(rng.integers(1, 12))
            rows.append((f"SPI-{k:06d}", day, parts[ci][0], q, round(q * parts[ci][1] * float(rng.lognormal(0, 0.35)), 2)))
    ctx.tables["ops_supply.spare_part_issue"] = pd.DataFrame(rows, columns=["issue_id", "issue_date", "part_class", "quantity", "value_usd"])
    # 6. customer gas nominations: power and water customers burn more gas when it is hot
    cps = ctx.tables["crm_contracts.counterparty"]
    names = cps.columns[1] if len(cps.columns) > 1 else cps.columns[0]
    buyers = cps[cps[names].astype(str).str.contains("Power|Utilities|Industrial Gas", regex=True)].iloc[:, 0].tolist()[:6] or cps.iloc[:4, 0].tolist()
    rows = []
    for cp in buyers:
        b = float(rng.uniform(18, 42))
        nom = b * (1 + 0.022 * (hot - 31)) * (1 + 0.02 * years) * rng.normal(1.0, 0.03, n)
        rows.append(pd.DataFrame({"counterparty_id": cp, "gas_day": d.date, "nominated_mmscf": np.round(nom, 3)}))
    ctx.tables["crm_contracts.gas_nomination_daily"] = pd.concat(rows, ignore_index=True)


# ----------------------------------------------------------------------------------------------- metadata

SOURCE_SYSTEMS = [
    ("PETRO_SCADA", "petro_scada", "Plant historian: compressor telemetry and metered gas throughput", "batch fixture (hourly)", "hourly", "warning", "Two telemetry gaps on C-301 (never received, not zeros)"),
    ("WELL_OPS", "well_ops", "Daily well production reporting with field and well master data", "PostgreSQL in place", "daily", "healthy", "About 3% of rows arrive 3-10 days late; the last week is provisional"),
    ("ERP_FINANCE", "erp_finance", "General ledger extracts: invoices, revenue allocation, operating costs, purchase orders, FX", "batch / CDC", "daily", "healthy", None),
    ("EAM_MAINT", "eam_maint", "Enterprise asset management: equipment, work orders, downtime", "incremental REST", "hourly", "healthy", None),
    ("LOGISTICS_TMS", "logistics_tms", "Pipeline transfers, terminal tanks and crude cargoes", "CSV / API", "daily", "healthy", None),
    ("HSE_PORTAL", "hse_portal", "Safety events and worked hours", "S3 / CSV", "monthly", "healthy", None),
    ("ENV_REPORTING", "env_reporting", "Flaring and emission estimates (illustrative formulas)", "spreadsheet / API", "monthly", "healthy", "Estimates use illustrative factors, not certified reporting"),
    ("CRM_CONTRACTS", "crm_contracts", "Counterparties and sales contracts (price basis, currency)", "API", "daily", "healthy", None),
    ("MARKET_CONTEXT", "market_context", "Synthetic benchmark prices and macro series with publication vintages", "approved demo fixtures", "daily", "healthy", "One macro figure revised after publication (vintage 2)"),
    ("UTILITIES", "utilities", "Site electricity metering per facility", "API", "daily", "healthy", None),
    ("FLEET_OPS", "fleet_ops", "Fuel issued to the vehicle fleet per depot", "CSV", "daily", "healthy", None),
    ("HR_WORKFORCE", "hr_workforce", "Monthly timesheets per corporate unit: headcount, regular and overtime hours", "batch", "monthly", "healthy", None),
    ("IT_SERVICE", "it_service", "IT service desk tickets", "REST", "hourly", "healthy", None),
    ("OPS_SUPPLY", "ops_supply", "Spare parts issued from the warehouses", "CDC", "daily", "healthy", None),
    ("WEATHER_SERVICE", "weather_service", "Daily site weather from a weather data provider", "API", "daily", "healthy", None),
    ("SAP_PP", "sap_pp", "SAP Production Planning: processed volume per plant", "SAP extract (OData)", "daily", "healthy", None),
    ("SAP_PM", "sap_pm", "SAP Plant Maintenance: maintenance orders with hours and cost", "SAP extract (OData)", "hourly", "healthy", None),
    ("SAP_HCM", "sap_hcm", "SAP Human Capital: headcount, open positions and contractors per unit", "SAP extract", "monthly", "healthy", None),
    ("LEGACY_EXPORTS", None, "Older CSV/Excel exports with messy conventions (onboarding demo)", "file upload", "ad hoc", "not_connected", "No files uploaded yet"),
]

METRICS = [
    # metric_id, name, version, status, owner, numerator, denominator, unit, grain, notes
    ("production_oil", "Oil production", 1, "certified", "Maya Fares", "SUM(well_ops.production_daily.oil_bbl)", None, "bbl (per day: bbl/day)", "well x day", "Oil and condensate at the wellhead. Never add gas without the BOE factor."),
    ("production_boe", "Production (BOE)", 1, "certified", "Maya Fares", "SUM(oil_bbl) + SUM(gas_mscf) / 6", None, "boe", "well x day", "BOE factor 6 Mscf per boe (documented conversion)."),
    ("net_production", "Net production", 1, "superseded", "Maya Fares", "SUM(oil_bbl) - SUM(water_bbl)", None, "bbl", "field x month", "Version 1 (operations): water removed. Conflicts with version 2."),
    ("net_production", "Net production", 2, "certified", "Maya Fares", "SUM(oil_bbl) + SUM(gas_mscf)/6 - fuel and flare share", None, "boe", "field x month", "Version 2 (steward decision 2026-09-30): saleable boe after fuel and flare."),
    ("realized_price", "Realized oil price", 1, "certified", "Yousef Darwish", "SUM(crude invoice amount_usd)", "SUM(crude invoice quantity)", "USD/bbl", "month", "Benchmark (GMS) plus the contract differential."),
    ("revenue", "Revenue", 1, "certified", "Hala Nasser", "SUM(erp_finance.commercial_invoice.amount_usd)", None, "USD", "revenue_month", "Recognized at loading (crude) or delivery month (gas); local currencies converted at the effective-dated FX rate."),
    ("operating_margin", "Operating margin (EBITDA-like)", 1, "certified", "Hala Nasser", "allocated revenue - operating costs", "allocated revenue", "% and USD", "division x month", "Operating costs = all erp_finance.operating_cost_monthly categories; no depreciation, tax or royalties."),
    ("lifting_cost", "Lifting cost", 1, "superseded", "Hala Nasser", "lifting_opex", "oil bbl", "USD/bbl", "field x month", "Version 1: lifting opex per barrel of oil only."),
    ("lifting_cost", "Lifting cost", 2, "certified", "Hala Nasser", "lifting_opex + chemicals + power_fuel + maintenance", "production boe", "USD/boe", "field x month", "Version 2 (steward decision 2026-09-30): field operating cost per boe."),
    ("plant_availability", "Plant availability", 1, "certified", "Rana Khalil", "compressor_available_hours", "compressor_calendar_hours", "%", "plant x day", None),
    ("capacity_utilization", "Capacity utilization", 1, "certified", "Rana Khalil", "inlet_mmscf", "nameplate_capacity_mmscf_d", "%", "plant x day", None),
    ("unplanned_downtime", "Unplanned downtime", 1, "certified", "Karim Aziz", "SUM(duration_hours) where downtime_category = unplanned", None, "hours", "asset x event", "Planned, unplanned and unknown are separate; never added together as one loss."),
    ("maintenance_compliance", "Maintenance compliance", 1, "certified", "Karim Aziz", "preventive work orders completed within 7 days of due", "preventive work orders due", "%", "facility x month", "Deferred and open orders count as not compliant."),
    ("flaring_intensity", "Flaring intensity", 1, "provisional", "Tariq Mansour", "flared Mscf", "production boe (thousands)", "Mscf per kboe", "month", "Modelled, uncertain; not certified emissions reporting."),
    ("emission_intensity", "Emission intensity", 1, "provisional", "Tariq Mansour", "SUM(tco2e)", "production kboe", "tCO2e/kboe", "month", "Illustrative factors (see method_note); not certified."),
    ("trir", "TRIR", 1, "certified", "Tariq Mansour", "recordable_injury + lost_time_injury events x 1,000,000", "worked hours", "per million hours", "month", "Per 1,000,000 worked hours (IOGP-style). Do not mix with per-200,000-hour rates."),
    ("inventory", "Crude inventory", 1, "certified", "Yousef Darwish", "closing_bbl", None, "bbl", "tank farm x day", "Opening + receipts - dispatched - losses = closing."),
    ("pipeline_loss", "Pipeline loss", 1, "certified", "Yousef Darwish", "SUM(measured_loss_bbl)", "SUM(shipped_bbl)", "%", "segment x day", None),
    ("price_exposure", "Price exposure", 1, "provisional", "Yousef Darwish", "oil revenue change for a 1 USD/bbl benchmark move", None, "USD per USD/bbl", "month", "Sold volume x 1 USD/bbl."),
    ("site_power", "Site power consumption", 1, "certified", "Rana Khalil", "SUM(utilities.site_power_daily.consumed_mwh)", None, "MWh", "facility x day", "Metered electricity; peaks with summer cooling."),
    ("diesel_use", "Fleet diesel use", 1, "certified", "Yousef Darwish", "SUM(fleet_ops.fuel_issue_daily.diesel_litres)", None, "litres", "depot x day", None),
    ("overtime_rate", "Overtime rate", 1, "certified", "Hala Nasser", "SUM(overtime_hours)", "SUM(regular_hours)", "%", "unit x month", "Peaks in the turnaround seasons."),
    ("it_tickets", "IT service tickets", 1, "provisional", "Maya Fares", "COUNT(it_service.service_ticket)", None, "tickets", "day", None),
    ("spare_part_demand", "Spare-part demand", 1, "certified", "Karim Aziz", "SUM(ops_supply.spare_part_issue.value_usd)", None, "USD", "day", "Issued from the warehouses, at standard cost."),
    ("gas_nominations", "Customer gas nominations", 1, "certified", "Yousef Darwish", "SUM(crm_contracts.gas_nomination_daily.nominated_mmscf)", None, "MMscf", "customer x gas day", "What customers asked to receive."),
    ("working_capital", "Working capital", 1, "gap", "Hala Nasser", None, None, "USD", "month", "Not computable: receivables and payables are not in the synthetic ERP extract."),
]


POLICY_TARGETS = [
    # metric_id, target_value, unit, direction, applies_to, set_by, effective_from, note
    ("trir", 0.80, "per million hours", "at_most", "group", "Tariq Mansour", "2024-01-01", "Group HSE policy target (synthetic)."),
    ("flaring_intensity", 45.0, "Mscf per kboe", "at_most", "group", "Tariq Mansour", "2024-01-01", "Illustrative target for a modelled metric."),
    ("emission_intensity", 9.0, "tCO2e per kboe", "at_most", "group", "Tariq Mansour", "2024-01-01", "Illustrative target for a modelled metric."),
    ("plant_availability", 97.0, "%", "at_least", "gas plants", "Rana Khalil", "2024-01-01", "Compressor availability target."),
    ("maintenance_compliance", 90.0, "%", "at_least", "all facilities", "Karim Aziz", "2024-01-01", "Preventive orders done within 7 days of due."),
    ("pipeline_loss", 0.25, "%", "at_most", "crude pipelines", "Yousef Darwish", "2024-01-01", "Measured loss over shipped volume."),
    ("compressor_vibration_alarm", 7.1, "mm/s", "at_most", "compressor trains", "Rana Khalil", "2024-01-01", "Illustrative vibration alarm level for the synthetic trains."),
]

# ----------------------------------------------------------------------------------------------- write

TYPES = {"int64": "bigint", "float64": "double precision", "bool": "boolean", "object": "text"}
COMMENTS = {
    "weather_service.site_weather_daily": "Daily weather per site (WEATHER_SERVICE): mean and maximum temperature in °C and humidity. Hot summers drive cooling power and customer gas demand. Five years of history.",
    "sap_pp.plant_output_daily": "Processed volume per gas plant per day (SAP PP), in thousand barrels of oil equivalent. Includes the planned spring shutdowns and unplanned trips. Five years of history.",
    "sap_pm.maintenance_order": "Maintenance orders (SAP PM), one row per order: created date, preventive or corrective, equipment class, unit, planned and actual hours and cost in USD. Corrective work comes in bursts and rises with heat. Five years of history.",
    "sap_hcm.headcount_monthly": "Headcount, open positions and contractors per corporate unit and month (SAP HCM). Five years of history.",
    "it_service.system_change": "IT system go-lives (IT change calendar): date, system and users affected. Each go-live is followed by a wave of service tickets. Five years of history.",
    "utilities.site_power_daily": "Daily metered electricity per facility (UTILITIES), in MWh, with the day's peak demand in MW. Cooling drives a summer peak; new equipment adds load every year. Five years of history.",
    "fleet_ops.fuel_issue_daily": "Diesel issued to the vehicle fleet per depot and day (FLEET_OPS), in litres, with the number of vehicles fuelled. Field activity is higher in the cool season. Five years of history.",
    "hr_workforce.timesheet_monthly": "Monthly timesheets per corporate unit (HR_WORKFORCE): headcount, regular hours and overtime hours. Overtime peaks in the autumn and spring turnarounds. Five years of history.",
    "it_service.service_ticket": "IT service desk tickets (IT_SERVICE), one row per ticket with the day it was opened, category, priority and unit. Five years of history.",
    "ops_supply.spare_part_issue": "Spare parts issued from the warehouses (OPS_SUPPLY), one row per issue with quantity and value in USD at standard cost. Demand rises in the turnaround seasons. Five years of history.",
    "crm_contracts.gas_nomination_daily": "Gas volumes customers nominated per gas day (CRM_CONTRACTS), in MMscf. Power and water customers nominate more in summer. Five years of history.",
    "well_ops.production_daily": "Daily production per well (WELL_OPS). Oil and condensate in bbl, gas in Mscf at the wellhead, water in bbl. Rows can arrive late: data_available_at is when the row was known; is_finalized is false for the last week (provisional). Gas wells at the East Gas Plant were choked when compressor capacity fell short.",
    "petro_scada.gas_throughput_daily": "Metered gas plant balance per day (PETRO_SCADA) in MMscf: inlet = fuel + shrinkage + flared + sales gas. available_capacity reflects compressor availability.",
    "petro_scada.sensor_reading": "Compressor telemetry (PETRO_SCADA). Missing intervals mean no reading was received; they are not zeros.",
    "erp_finance.commercial_invoice": "Sales invoices (ERP_FINANCE). amount_local in the invoice currency, amount_usd converted with the effective-dated FX rate. Crude in bbl, gas in MMBtu.",
    "erp_finance.revenue_allocation_monthly": "Monthly revenue allocated to fields (ERP_FINANCE). Crude revenue pro-rata to field oil delivered into the terminal's tanks; gas revenue pro-rata to field gas delivered to the plant inlet. Sums to the invoices of the month.",
    "erp_finance.operating_cost_monthly": "Monthly operating costs per cost center (field or gas plant) and category, USD (ERP_FINANCE).",
    "eam_maint.maintenance_work_order": "Maintenance work orders (EAM_MAINT): preventive, corrective, workover, inspection. Deferred or open preventive orders are not compliant.",
    "eam_maint.downtime_event": "Downtime events for wells and equipment (EAM_MAINT). downtime_category: planned, unplanned, unknown - never add them as one loss.",
    "logistics_tms.storage_inventory_daily": "Terminal tank farm balance per day, bbl: opening + receipts - dispatched - losses = closing.",
    "logistics_tms.pipeline_transfer": "Daily crude pipeline transfers, bbl: shipped - measured loss = received.",
    "logistics_tms.cargo": "Crude cargoes lifted at the terminals; delay_days = loaded_date - scheduled_load_date.",
    "env_reporting.emission_estimate": "Monthly emission estimates in tCO2e from ILLUSTRATIVE formulas (method_note). Not certified emissions reporting.",
    "env_reporting.flaring_daily": "Daily flared gas per facility, Mscf; non-routine flaring when the gas plant compressors could not take the gas.",
    "hse_portal.safety_event": "Safety events (HSE_PORTAL). TRIR = (recordable_injury + lost_time_injury) x 1,000,000 / worked hours.",
    "hse_portal.worked_hours": "Worked hours per corporate unit per month.",
    "market_context.benchmark_price": "SYNTHETIC daily benchmark prices: Gulf Marker Synthetic crude (USD/bbl) and a gas hub price (USD/MMBtu). Not real market data.",
    "market_context.macro_observation": "SYNTHETIC monthly macro series with publication vintages: use the vintage published before a forecast origin.",
    "crm_contracts.contract": "Sales contracts: price = benchmark + price_differential, in the contract currency.",
    "demo_meta.metric_definition": "Business metric definitions (glossary) with owner, numerator, denominator, unit and version; superseded versions are kept.",
    "demo_meta.source_system": "Synthetic source systems of the demo tenant with their ingestion path and health.",
    "demo_meta.dataset_version": "The synthetic dataset version, seed and profile: every narrated figure is reproducible from it.",
    "demo_meta.policy_target": "Policy targets per metric (synthetic): value, unit, whether the result should be at most or at least the target, owner.",
}


def write(ctx: Ctx, dsn_base: str, reset: bool) -> dict[str, int]:
    admin = dsn_base + "/postgres"
    with psycopg.connect(admin, autocommit=True) as c:
        exists = c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,)).fetchone()
        if exists and reset:
            c.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()", (DB,))
            c.execute(f'DROP DATABASE "{DB}"')
            exists = None
        if not exists:
            c.execute(f'CREATE DATABASE "{DB}"')
    counts = {}
    with psycopg.connect(f"{dsn_base}/{DB}", autocommit=False) as c:
        for name, df in ctx.tables.items():
            schema, table = name.split(".")
            c.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
            c.execute(f'DROP TABLE IF EXISTS "{schema}"."{table}" CASCADE')
            cols = []
            for col in df.columns:
                s = df[col]
                if pd.api.types.is_datetime64_any_dtype(s):
                    typ = "timestamptz" if getattr(s.dt, "tz", None) is not None else "timestamp"
                else:
                    sample = s.dropna().iloc[0] if s.notna().any() else None
                    if isinstance(sample, datetime):
                        typ = "timestamptz"
                    elif isinstance(sample, date):
                        typ = "date"
                    elif isinstance(sample, (bool, np.bool_)):
                        typ = "boolean"
                    elif isinstance(sample, (int, np.integer)) and not isinstance(sample, bool):
                        typ = "bigint"
                    elif isinstance(sample, (float, np.floating)):
                        typ = "numeric" if any(k in col for k in ("usd", "amount", "price", "cost")) else "double precision"
                    else:
                        typ = "text"
                cols.append(f'"{col}" {typ}')
            c.execute(f'CREATE TABLE "{schema}"."{table}" ({", ".join(cols)})')
            buf = io.StringIO()
            df.to_csv(buf, index=False, header=False, na_rep="\\N")
            buf.seek(0)
            with c.cursor().copy(f'COPY "{schema}"."{table}" FROM STDIN WITH (FORMAT csv, NULL \'\\N\')') as cp:
                while chunk := buf.read(1 << 20):
                    cp.write(chunk)
            if name in COMMENTS:
                c.execute(sql.SQL("COMMENT ON TABLE {}.{} IS {}").format(sql.Identifier(schema), sql.Identifier(table), sql.Literal(COMMENTS[name])))
            counts[name] = len(df)
        keys = {
            "well_ops.zone": "zone_code", "well_ops.division": "division_id", "well_ops.basin": "basin_id", "well_ops.field": "field_id",
            "well_ops.well": "well_id", "eam_maint.facility": "facility_id", "eam_maint.equipment": "equipment_id",
            "eam_maint.maintenance_work_order": "work_order_id", "eam_maint.downtime_event": "downtime_id",
            "logistics_tms.pipeline_segment": "segment_id", "logistics_tms.cargo": "cargo_id", "logistics_tms.pipeline_transfer": "transfer_id",
            "crm_contracts.counterparty": "counterparty_id", "crm_contracts.contract": "contract_id", "erp_finance.supplier": "supplier_id",
            "erp_finance.commercial_invoice": "invoice_id", "erp_finance.procurement_order": "po_id", "hse_portal.safety_event": "event_id",
            "hse_portal.corporate_unit": "unit_id",
        }
        for t_, k in keys.items():
            s, t2 = t_.split(".")
            c.execute(f'ALTER TABLE "{s}"."{t2}" ADD PRIMARY KEY ("{k}")')
        fks = [
            ("well_ops.field", "basin_id", "well_ops.basin"), ("well_ops.field", "zone_code", "well_ops.zone"),
            ("well_ops.field", "division_id", "well_ops.division"), ("well_ops.well", "field_id", "well_ops.field"),
            ("well_ops.production_daily", "well_id", "well_ops.well"), ("well_ops.production_daily", "field_id", "well_ops.field"),
            ("well_ops.field", "gas_plant_id", "eam_maint.facility"), ("well_ops.field", "crude_terminal_id", "eam_maint.facility"),
            ("eam_maint.facility", "zone_code", "well_ops.zone"), ("eam_maint.facility", "division_id", "well_ops.division"),
            ("eam_maint.equipment", "facility_id", "eam_maint.facility"),
            ("eam_maint.maintenance_work_order", "equipment_id", "eam_maint.equipment"), ("eam_maint.maintenance_work_order", "well_id", "well_ops.well"),
            ("eam_maint.maintenance_work_order", "supplier_id", "erp_finance.supplier"),
            ("eam_maint.downtime_event", "equipment_id", "eam_maint.equipment"), ("eam_maint.downtime_event", "well_id", "well_ops.well"),
            ("eam_maint.downtime_event", "work_order_id", "eam_maint.maintenance_work_order"),
            ("petro_scada.gas_throughput_daily", "facility_id", "eam_maint.facility"), ("petro_scada.sensor_reading", "equipment_id", "eam_maint.equipment"),
            ("env_reporting.flaring_daily", "facility_id", "eam_maint.facility"), ("env_reporting.emission_estimate", "facility_id", "eam_maint.facility"),
            ("logistics_tms.pipeline_transfer", "segment_id", "logistics_tms.pipeline_segment"),
            ("logistics_tms.storage_inventory_daily", "facility_id", "eam_maint.facility"),
            ("logistics_tms.cargo", "counterparty_id", "crm_contracts.counterparty"), ("logistics_tms.cargo", "contract_id", "crm_contracts.contract"),
            ("logistics_tms.cargo", "terminal_id", "eam_maint.facility"),
            ("crm_contracts.contract", "counterparty_id", "crm_contracts.counterparty"),
            ("erp_finance.commercial_invoice", "cargo_id", "logistics_tms.cargo"), ("erp_finance.commercial_invoice", "contract_id", "crm_contracts.contract"),
            ("erp_finance.commercial_invoice", "counterparty_id", "crm_contracts.counterparty"),
            ("erp_finance.revenue_allocation_monthly", "field_id", "well_ops.field"),
            ("erp_finance.operating_cost_monthly", "division_id", "well_ops.division"),
            ("erp_finance.procurement_order", "supplier_id", "erp_finance.supplier"),
            ("hse_portal.worked_hours", "unit_id", "hse_portal.corporate_unit"), ("hse_portal.safety_event", "unit_id", "hse_portal.corporate_unit"),
        ]
        for src, col, dst in fks:
            s1, t1 = src.split(".")
            s2, t2 = dst.split(".")
            pk = keys[dst]
            c.execute(f'ALTER TABLE "{s1}"."{t1}" ADD FOREIGN KEY ("{col}") REFERENCES "{s2}"."{t2}" ("{pk}")')
        for idx in ("well_ops.production_daily(prod_date)", "well_ops.production_daily(field_id, prod_date)",
                    "petro_scada.sensor_reading(equipment_id, reading_time_utc)", "petro_scada.gas_throughput_daily(facility_id, flow_date)"):
            s, rest = idx.split(".", 1)
            c.execute(f'CREATE INDEX ON "{s}".{rest}')
        c.commit()
    return counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=list(PROFILES), default="medium")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    ctx = Ctx(rng=np.random.default_rng(SEED), profile=PROFILES[a.profile], tables={})
    dims(ctx)
    market(ctx)
    w = assets(ctx)
    av = availability(ctx)
    production(ctx, w, av)
    telemetry(ctx, av)
    maintenance(ctx)
    logistics_and_sales(ctx)
    finance(ctx)
    hse_and_emissions(ctx)
    support_operations(ctx)
    ctx.tables["demo_meta.source_system"] = pd.DataFrame(SOURCE_SYSTEMS, columns=[
        "source_code", "schema_name", "description", "ingestion_path", "refresh_cadence", "health_status", "health_note"])
    ctx.tables["demo_meta.metric_definition"] = pd.DataFrame(METRICS, columns=[
        "metric_id", "metric_name", "version", "status", "owner", "numerator", "denominator", "unit", "grain", "notes"])
    ctx.tables["demo_meta.policy_target"] = pd.DataFrame(POLICY_TARGETS, columns=[
        "metric_id", "target_value", "unit", "direction", "applies_to", "set_by", "effective_from", "note"])
    ctx.tables["demo_meta.person"] = pd.DataFrame(
        [(f"P-{i + 1:03d}", n, r, n.lower().replace(" ", ".") + "@demo.example") for i, (n, r) in enumerate(PEOPLE)],
        columns=["person_id", "full_name", "role_title", "email"])
    counts = {k: len(v) for k, v in ctx.tables.items()}
    ctx.tables["demo_meta.dataset_version"] = pd.DataFrame([(DEMO_VERSION, TENANT, SEED, a.profile, str(START), str(END),
                                                             datetime.now(timezone.utc), sum(counts.values()),
                                                             "SYNTHETIC DEMO DATA - NOT REAL OPERATIONAL INFORMATION")],
                                                           columns=["demo_version", "tenant_id", "generator_seed", "scale_profile", "window_start", "window_end", "generated_at", "total_rows", "label"])
    user = os.environ.get("POSTGRES_USER", "postgres")
    pw = os.environ["POSTGRES_PASSWORD"]
    host = os.environ.get("DEMO_PG_HOST", "localhost")
    port = os.environ.get("DEMO_PG_PORT", os.environ.get("POSTGRES_PORT", "5432"))
    counts = write(ctx, f"postgresql://{user}:{pw}@{host}:{port}", a.reset)
    for k, v in sorted(counts.items()):
        print(f"{k:48s} {v:>9,d}")
    print(f"{DB}: {sum(counts.values()):,d} rows in {time.time() - t0:.0f}s (profile {a.profile}, seed {SEED}, {DEMO_VERSION})")


if __name__ == "__main__":
    main()
