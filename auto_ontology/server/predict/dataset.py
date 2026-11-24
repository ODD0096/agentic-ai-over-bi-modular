"""Point-in-time datasets and the data quality gate.

A target is defined on the tenant's own database (any table the catalog knows): a date column, a measure and how it
aggregates. The series is read through the tenant's connector with warehouse-neutral SQL (one GROUP BY on the date
column) and shaped per period in Python, so it works on any supported warehouse.

Every period carries when it was known (`available_at`): from an availability column when the table has one (for
example `data_available_at`), otherwise period end + a configured lag. Training at an origin only uses periods known at
that origin (the Point-in-Time Data Gate); late periods are reported, never silently used.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pandera.pandas as pa
import psycopg
from psycopg.rows import dict_row

from auto_ontology.server.packs import tenantdb

DATA_ROOT = Path(os.environ.get("PREDICT_DATA_DIR", "/data/predict"))
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
AVAILABILITY_NAMES = ("data_available_at", "available_at", "published_at", "ingested_at", "loaded_at")


# ----------------------------------------------------------------------------------------------- catalog


def catalog_columns(database: str) -> dict[str, dict[str, Any]]:
    """{schema.table: {description, columns: {name: {type, description}}}} for the tenant's database."""
    with psycopg.connect(tenantdb._catalog_dsn(), row_factory=dict_row) as c:
        rows = c.execute(
            """SELECT s.name AS schema_name, t.name AS table_name, t.description AS table_desc, col.name AS column_name,
                      col.data_type, coalesce(ca.description, col.description) AS column_desc, ca.name AS attribute
               FROM catalog_database d JOIN catalog_schema s ON s.database_id = d.id JOIN catalog_table t ON t.schema_id = s.id
               JOIN catalog_column col ON col.table_id = t.id
               LEFT JOIN column__has_attribute ha ON ha.column_id = col.id LEFT JOIN column_attribute ca ON ca.id = ha.attribute_id
               WHERE d.name = %s ORDER BY s.name, t.name, col.ordinal_position""",
            (database,),
        ).fetchall()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        t = out.setdefault(f"{r['schema_name']}.{r['table_name']}", {"description": r["table_desc"], "columns": {}})
        t["columns"][r["column_name"]] = {"type": (r["data_type"] or "").lower(), "description": r["column_desc"], "attribute": r["attribute"]}
    return out


def is_date(t: str) -> bool:
    return any(k in t for k in ("date", "timestamp", "time"))


def is_numeric(t: str) -> bool:
    return any(k in t for k in ("int", "numeric", "double", "real", "float", "decimal", "number", "money"))


# What a monthly target is (PF-P0-02, M3 FF-PF-02/03), from the target's settings:
#   flow · sum                 the month's total (production volume, cost)
#   flow · sum · per_day       a daily rate: the month's total ÷ the days observed (kbbl/d)
#   flow · avg                 time-weighted average: each day observed counts once (a price, a rate)
#   flow · avg · per_day       the same time-weighted average (accepted: the per-day division of daily averages)
#   flow · wavg                observation-weighted average: every row counts (an average over transactions)
#   flow · count               the number of rows in the month
#   stock · sum or avg         the value on the month's last day observed (inventory, balance)
#   stock · count              the number of rows on the month's last day observed (accounts in a month-end snapshot)
AGGREGATIONS = ("sum", "avg", "wavg", "count")


def invalid_combination(target: dict[str, Any]) -> str | None:
    """A combination of settings that has no single meaning is refused when the target is saved, never guessed."""
    agg, stock, per_day = target.get("aggregation", "sum"), target.get("semantics") == "stock", bool(target.get("per_day"))
    if stock and per_day:
        return "A stock is a month-end value: it cannot be per day."
    if stock and agg == "wavg":
        return "A stock takes the month's last value: an observation-weighted average does not apply."
    if agg == "wavg" and per_day:
        return "An observation-weighted average is already an average: it cannot also be per day."
    return None


def check_target(database: str, target: dict[str, Any]) -> dict[str, Any]:
    """Validate every identifier of a target against the catalog (nothing the catalog does not know is ever queried)."""
    cols = catalog_columns(database)
    table = target.get("table", "")
    if table not in cols:
        raise ValueError(f"Unknown table {table!r}")
    have = cols[table]["columns"]
    for key in ("date_column", "measure_column", "entity_column", "state_column", "availability_column", "segment_column"):
        name = target.get(key)
        if name is None:
            continue
        if not _IDENT.match(str(name)) or name not in have:
            raise ValueError(f"Unknown column {name!r} in {table}")
    scope = target.get("scope")
    if scope is not None:
        col, val = scope.get("column"), scope.get("value")
        if not col or not _IDENT.match(str(col)) or col not in have:
            raise ValueError(f"Unknown scope column {col!r} in {table}")
        if not isinstance(val, str) or not val.strip():
            raise ValueError("A scope needs the value to forecast, for example one field or business unit.")
        if "--" in val or "/*" in val or ";" in val or any(ord(c) < 32 for c in val):
            raise ValueError("This scope value contains characters that cannot be used in a filter.")
    elif target.get("kind") == "forecast" and (target.get("entity_column") or target.get("segment_column")):
        raise ValueError("Say what this forecast covers: choose one value of the entity or segment column, or leave the column out "
                         "for the whole table.")
    if not is_date(have[target["date_column"]]["type"]):
        raise ValueError(f"{target['date_column']} is not a date column")
    if target.get("measure_column") and target.get("aggregation") != "count" and not is_numeric(have[target["measure_column"]]["type"]):
        raise ValueError(f"{target['measure_column']} is not numeric")
    if target.get("aggregation", "sum") not in AGGREGATIONS:
        raise ValueError("aggregation must be " + ", ".join(AGGREGATIONS))
    if target.get("semantics", "flow") not in ("flow", "stock"):
        raise ValueError("semantics must be flow or stock")
    bad = invalid_combination(target)
    if bad:
        raise ValueError(bad)
    if not target.get("availability_column"):
        found = next((c for c in AVAILABILITY_NAMES if c in have and is_date(have[c]["type"])), None)
        target = {**target, "availability_column": found}
    return target


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _qt(table: str) -> str:
    schema, t = table.split(".", 1)
    return f"{_q(schema)}.{_q(t)}"


def _scope_sql(target: dict[str, Any]) -> str:
    scope = target.get("scope")
    if not scope:
        return ""
    return f" AND {_q(scope['column'])} = '" + str(scope["value"]).replace("'", "''") + "'"


def scope_value_exists(database: str, target: dict[str, Any]) -> bool:
    """A chosen scope must select rows in the source, so a misspelt unit is refused instead of training on nothing."""
    return bool(tenantdb.query(database, f"SELECT 1 AS x FROM {_qt(target['table'])} WHERE 1=1{_scope_sql(target)} LIMIT 1"))


def scope_label(target: dict[str, Any]) -> str:
    """What the forecast covers, in words: one selected value, or every row of the table."""
    scope = target.get("scope")
    return f"{scope['column']} = {scope['value']}" if scope else "the whole source table"


# ----------------------------------------------------------------------------------------------- series


def series(database: str, target: dict[str, Any], lag_days: int = 0) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Monthly series for a forecast target: period (month start), value, available_at, rows, days_observed."""
    d, m, agg = target["date_column"], target.get("measure_column"), target.get("aggregation", "sum")
    av = target.get("availability_column")
    measure = "count(*)" if agg == "count" or not m else f"{'sum' if agg == 'sum' else 'avg'}({_q(m)})"
    sql = (f"SELECT {_q(d)} AS d, {measure} AS v, count(*) AS n" + (f", max({_q(av)}) AS a" if av else "")
           + f" FROM {_qt(target['table'])} WHERE {_q(d)} IS NOT NULL{_scope_sql(target)} GROUP BY {_q(d)} ORDER BY 1")
    raw = pd.DataFrame(tenantdb.query(database, sql))
    info: dict[str, Any] = {"sql": sql, "source_rows": int(raw["n"].sum()) if len(raw) else 0,
                            "availability": f"column {av}" if av else f"period end + {lag_days} day(s) (no availability column)"}
    if raw.empty:
        return pd.DataFrame(columns=["period", "value", "available_at", "rows", "days_observed"]), info
    raw["d"] = pd.to_datetime(raw["d"]).dt.tz_localize(None)
    raw["v"] = pd.to_numeric(raw["v"], errors="coerce")
    raw["period"] = raw["d"].dt.to_period("M")
    g = raw.groupby("period")
    if target.get("semantics") == "stock":
        last = raw.sort_values("d").groupby("period").tail(1).set_index("period")
        value = last["v"]
    elif target.get("per_day"):
        value = g["v"].sum() / g["d"].nunique()
    elif agg == "wavg":
        # an observation-weighted average: every row counts (the SQL's daily average × that day's rows)
        value = (raw["v"] * raw["n"]).groupby(raw["period"]).sum() / g["n"].sum()
    elif agg == "avg":
        # PF-P0-02 (M3 FF-PF-02): an average target (a price, a rate) is the time-weighted average over the days observed
        # — each day's average counts once, whatever its number of rows — never the sum of the daily averages
        value = g["v"].sum() / g["d"].nunique()
    else:
        value = g["v"].sum()  # a flow: the month's total
    df = pd.DataFrame({"value": value, "rows": g["n"].sum(), "days_observed": g["d"].nunique(), "last_day": g["d"].max()})
    if av:
        df["available_at"] = pd.to_datetime(g["a"].max(), utc=True).dt.tz_localize(None)
    else:
        df["available_at"] = [p.end_time.normalize() + timedelta(days=lag_days) for p in df.index]
    df = df.reset_index()
    # a flow's last month is partial when its days stop well before month end; a source with one row per month, dated
    # on the month's first day (a monthly table), holds whole months and is never partial
    monthly_rows = bool((raw["d"].dt.day == 1).all() and (df["days_observed"] == 1).all())
    if target.get("semantics") != "stock" and len(df) and not monthly_rows:
        p = df.iloc[-1]
        if p["last_day"] < (p["period"].end_time.normalize() - timedelta(days=3)) and not target.get("per_day"):
            info["dropped_partial_period"] = str(p["period"])
            df = df.iloc[:-1]
    df["period"] = df["period"].dt.to_timestamp()
    return df[["period", "value", "available_at", "rows", "days_observed"]], info


# ----------------------------------------------------------------------------------------------- quality gate

SCHEMA = pa.DataFrameSchema(
    {
        "period": pa.Column("datetime64[ns]", unique=True, nullable=False),
        "value": pa.Column(float, nullable=False),
        "available_at": pa.Column("datetime64[ns]", nullable=False),
    },
    strict=False,
    coerce=True,
)


class GapError(ValueError):
    """The series misses months between its first and last period, and the policy refuses gaps."""

    def __init__(self, months: list[str]) -> None:
        self.months = months
        super().__init__(f"{len(months)} month(s) missing between the first and last period: {', '.join(months[:12])}"
                         + (" …" if len(months) > 12 else ""))


def missing_months(df: pd.DataFrame) -> list[str]:
    if df.empty:
        return []
    p = pd.to_datetime(df["period"])
    full = pd.period_range(p.min(), p.max(), freq="M").to_timestamp()
    return [g.date().isoformat() for g in sorted(set(full) - set(p))]


def calendar(df: pd.DataFrame, policy: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """The series on a full monthly calendar, so that a row position is a month and a step is a calendar month.

    policy "refuse": a missing month raises GapError (official runs). policy "impute": a missing month is filled by
    linear interpolation between its neighbouring months, flagged `imputed` and recorded; it becomes known only when the
    next real month is known (its availability is that month's), so the point-in-time gate stays honest. Imputed months
    are never scored as actuals in a backtest."""
    if policy not in ("refuse", "impute"):
        raise ValueError("gap policy must be refuse or impute")
    out = df.sort_values("period").reset_index(drop=True).copy()
    out["period"] = pd.to_datetime(out["period"])
    if "imputed" not in out.columns:
        out["imputed"] = False
    gaps = missing_months(out)
    record: dict[str, Any] = {"policy": policy, "periods": gaps}
    if not gaps:
        return out, record
    if policy == "refuse":
        raise GapError(gaps)
    full = pd.date_range(out["period"].min(), out["period"].max(), freq="MS")
    out = out.set_index("period").reindex(full)
    out.index.name = "period"
    filled = (out["value"].isna() & out["imputed"].isna()).to_numpy()
    was = out["imputed"].map(lambda x: bool(x) if isinstance(x, (bool, np.bool_)) else False).to_numpy(dtype=bool)
    out["value"] = out["value"].astype(float).interpolate(method="linear")
    out["available_at"] = pd.to_datetime(out["available_at"]).bfill()
    for c in ("rows", "days_observed"):
        if c in out.columns:
            out[c] = out[c].fillna(0)
    out["imputed"] = filled | was
    record["method"] = "linear interpolation between the neighbouring months; known when the next real month is known"
    return out.reset_index(), record


def _restatements(df: pd.DataFrame, previous: pd.DataFrame | None) -> list[dict[str, Any]] | None:
    """Periods present in an earlier snapshot of the same target whose value changed since (None: no snapshot)."""
    if previous is None or previous.empty or df.empty:
        return None
    prev = previous.copy()
    if "imputed" in prev.columns:
        prev = prev[~prev["imputed"].astype(bool)]
    cur = df[~df["imputed"].astype(bool)] if "imputed" in df.columns else df
    j = cur[["period", "value"]].merge(prev[["period", "value"]], on="period", suffixes=("", "_before"))
    changed = j[(j["value"] - j["value_before"]).abs() > 1e-9 * np.maximum(1.0, j["value_before"].abs())]
    return [{"period": pd.Timestamp(p).date().isoformat(), "before": float(b), "now": float(v)}
            for p, v, b in zip(changed["period"], changed["value"], changed["value_before"])]


def leakage_check(df: pd.DataFrame, info: dict[str, Any], previous: pd.DataFrame | None = None,
                  now: datetime | None = None) -> dict[str, Any]:
    """What can be verified about leakage, and what is assumed (stated, never reported as a pass).

    Verified: no period lies in the future; no period is known before it began (an availability before the month starts
    means the availability column is wrong, so the point-in-time gate cannot be trusted); a flow known before its month
    ended is flagged; values restated since the earlier snapshot of the same target (backtests at earlier origins then
    use today's values, not the values known then). Assumed: the availability rule when there is no availability column,
    and the absence of restatements when there is no earlier snapshot."""
    t_now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz="UTC")
    if t_now.tzinfo is not None:
        t_now = t_now.tz_convert("UTC").tz_localize(None)
    problems: list[str] = []
    warns: list[str] = []
    evidence: dict[str, Any] = {}
    assumptions: list[str] = []
    if len(df):
        per = pd.to_datetime(df["period"])
        av = pd.to_datetime(df["available_at"])
        future = per[per > t_now]
        if len(future):
            problems.append(f"{len(future)} period(s) lie in the future")
            evidence["future_periods"] = [p.date().isoformat() for p in future][:24]
        before_start = per[av < per]
        if len(before_start):
            problems.append(f"{len(before_start)} period(s) are marked known before their month began")
            evidence["known_before_period_start"] = [p.date().isoformat() for p in before_start][:24]
        month_end = per + pd.offsets.MonthEnd(0)
        early = per[(av >= per) & (av < month_end.dt.normalize())]
        if len(early):
            warns.append(f"{len(early)} period(s) are marked known before their month ended")
            evidence["known_before_period_end"] = [p.date().isoformat() for p in early][:24]
    avail = str(info.get("availability") or "")
    if not avail.startswith("column"):
        assumptions.append(f"Availability is assumed, not observed: {avail or 'period end + the configured lag'}.")
    rest = _restatements(df, previous)
    if rest is None:
        assumptions.append("No earlier snapshot of this target to compare with: backtests assume past values were not "
                           "restated after they were first known.")
    elif rest:
        warns.append(f"{len(rest)} period(s) were restated since the earlier snapshot; backtests at earlier origins use "
                     "today's values, not the values known then")
        evidence["restated"] = rest[:24]
    status = "fail" if problems else "warn" if warns else "pass"
    detail = ("; ".join(problems + warns) + ". " if problems or warns else "No future periods, no period known before it "
              "began, no restatement detected. ") + "At each origin only periods known at that origin are used."
    if assumptions:
        detail += " Assumptions: " + " ".join(assumptions)
    return {"check": "leakage", "status": status, "detail": detail, "evidence": evidence or None, "assumptions": assumptions}


def quality(df: pd.DataFrame, settings: dict[str, Any], info: dict[str, Any], previous: pd.DataFrame | None = None) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add(name: str, status: str, detail: str, evidence: Any = None) -> None:
        checks.append({"check": name, "status": status, "detail": detail, "evidence": evidence})

    try:
        SCHEMA.validate(df, lazy=True)
        add("schema", "pass", "Periods unique, values numeric and present, availability known (Pandera schema).")
    except pa.errors.SchemaErrors as exc:
        add("schema", "fail", "The series breaks its schema (Pandera).", exc.failure_cases.head(10).astype(str).to_dict("records"))
    real = df[~df["imputed"].astype(bool)] if "imputed" in df.columns else df
    n = len(real)
    if n:
        gaps = missing_months(real)
        add("missing_periods", "warn" if gaps else "pass",
            f"{len(gaps)} missing month(s) between the first and last period. A forecast reads months on the calendar: "
            "an official run refuses a gap; an experiment fills it by interpolation and records it." if gaps else
            "No missing month between the first and last period.", gaps[:24])
    hard, rule = settings["hard_min_periods"], settings["min_history_periods"]
    add("history", "fail" if n < hard else "warn" if n < rule else "pass",
        f"{n} monthly periods; screening rule {rule} (configurable), hard minimum {hard}.")
    if n >= 6:
        v = real["value"].astype(float).to_numpy()
        med = float(np.median(v))
        mad = float(np.median(np.abs(v - med))) or 1e-9
        z = np.abs(v - med) / (1.4826 * mad)
        out = [real["period"].iloc[i].date().isoformat() for i in np.where(z > 4)[0]]
        add("outliers", "warn" if out else "pass", f"{len(out)} period(s) more than 4 robust deviations from the median.", out)
        dv = np.diff(v)
        dmed = float(np.median(dv))
        dmad = float(np.median(np.abs(dv - dmed))) or 1e-9
        jumps = [real["period"].iloc[i + 1].date().isoformat() for i in np.where(np.abs(dv - dmed) / (1.4826 * dmad) > 6)[0]]
        add("level_shift", "warn" if jumps else "pass",
            f"{len(jumps)} abrupt level change(s): review whether a business definition changed.", jumps)
    late = real[real["available_at"] > real["period"] + pd.offsets.MonthEnd(0) + pd.Timedelta(days=settings["freshness_days"])]
    add("late_data", "warn" if len(late) else "pass", f"{len(late)} period(s) became available more than "
        f"{settings['freshness_days']} days after period end.", [p.date().isoformat() for p in late["period"]][:24])
    if (real["value"] < 0).any():
        add("negative_values", "warn", "Some periods are negative; check they are legitimate corrections.",
            [p.date().isoformat() for p in real[real["value"] < 0]["period"]][:24])
    if info.get("dropped_partial_period"):
        add("partial_period", "warn", f"The last month ({info['dropped_partial_period']}) is incomplete and was left out.")
    leak = leakage_check(real, info, previous)
    checks.append(leak)
    status = "fail" if any(c["status"] == "fail" for c in checks) else "warn" if any(c["status"] == "warn" for c in checks) else "pass"
    return {"status": status, "checks": checks, "assumptions": leak["assumptions"]}


def driver_checks(df: pd.DataFrame, settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Checks on the driver columns of a feature frame: months a driver does not cover (never back-filled), months filled
    with the last known value, values known before their month began (fail), and late driver data."""
    out: list[dict[str, Any]] = []
    uncovered = int(df.attrs.get("driver_uncovered_months", 0) or 0)
    if uncovered:
        out.append({"check": "driver_coverage", "status": "warn",
                    "detail": f"The first {uncovered} month(s) of the target have no value for every driver; they are left out "
                              "(never back-filled with later values), so training starts where every driver is known.",
                    "evidence": {"months_left_out": uncovered}})
    for col in [c for c in df.columns if c.startswith("drv:")]:
        label = col[4:]
        lead = int(df[col].isna().cummin().sum())
        filled = df.get(f"drv_filled:{label}")
        n_fill = int(filled.astype(bool).sum()) if filled is not None else 0
        at = pd.to_datetime(df[f"drv_at:{label}"]) if f"drv_at:{label}" in df.columns else None
        status, notes, ev = "pass", [], {}
        if lead:
            status = "warn"
            notes.append(f"the first {lead} month(s) of the target have no value for every driver: training starts where every "
                         "driver is known (never back-filled)")
            ev["uncovered_first_months"] = lead
        if n_fill:
            status = "warn"
            notes.append(f"{n_fill} month(s) carry the last known value forward")
        if at is not None:
            per = pd.to_datetime(df["period"])
            was_filled = filled.astype(bool) if filled is not None else pd.Series(False, index=df.index)
            src = df[col].notna() & ~was_filled
            bad = per[src & (at < per)]
            if len(bad):
                status = "fail"
                notes.append(f"{len(bad)} value(s) are marked known before their month began")
                ev["known_before_period_start"] = [p.date().isoformat() for p in bad][:24]
            lim = per + pd.offsets.MonthEnd(0) + pd.Timedelta(days=settings.get("freshness_days", 45))
            late = per[src & (at > lim)]
            if len(late):
                status = "warn" if status == "pass" else status
                notes.append(f"{len(late)} value(s) became available late; at an origin before then they are not used")
        out.append({"check": f"driver:{label}", "status": status,
                    "detail": (f"{label}: " + "; ".join(notes) + ".") if notes else f"{label}: covers every month, known in time.",
                    "evidence": ev or None})
    return out


def add_checks(qual: dict[str, Any], extra: list[dict[str, Any]]) -> dict[str, Any]:
    checks = list(qual["checks"]) + list(extra)
    status = "fail" if any(c["status"] == "fail" for c in checks) else "warn" if any(c["status"] == "warn" for c in checks) else "pass"
    return {**qual, "checks": checks, "status": status}


def store_dataset(tenant_id: str, spec_id: int, df: pd.DataFrame) -> tuple[str, str]:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    content = buf.getvalue().encode()
    version = hashlib.sha256(content).hexdigest()[:16]
    path = DATA_ROOT / tenant_id / "datasets" / f"spec{spec_id}-{version}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return version, str(path)


def load_dataset(path: str) -> pd.DataFrame:
    """A stored feature frame. Older datasets have only the target columns; newer ones also hold `imputed` and, when the
    prediction has drivers, every driver column with its availability (`drv:`, `drv_at:`, `drv_filled:`)."""
    df = pd.read_csv(path, parse_dates=["period", "available_at"])
    for c in df.columns:
        if c.startswith("drv_at:"):
            df[c] = pd.to_datetime(df[c])
        elif c.startswith("drv_filled:") or c == "imputed":
            df[c] = df[c].astype(str).str.lower().isin(("true", "1"))
    return df


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def month_add(d: date, k: int) -> date:
    y, m = d.year, d.month + k
    while m > 12:
        m -= 12
        y += 1
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1)


# ----------------------------------------------------------------------------------------------- drivers

def driver_label(d: dict[str, Any]) -> str:
    return d.get("label") or f"{d['table'].split('.')[-1].replace('_', ' ')} {d.get('measure_column') or 'rows'}".capitalize()


def with_drivers(database: str, df: pd.DataFrame, drivers: list[dict[str, Any]], lag_days: int = 0) -> pd.DataFrame:
    """The target series with one column per driver ("drv:<label>"), aligned on the calendar month, plus when each value
    became known ("drv_at:<label>") and whether it was carried forward ("drv_filled:<label>").

    A month the driver lacks after its first value takes the last known value (and its availability); months before the
    driver's first value are never back-filled with later values: the frame starts at the first month every driver is
    known (the number of months left out is in `attrs["driver_uncovered_months"]`), so every engine trains on the same
    months and a stored frame is exactly what the model saw. A driver column already in the frame (a stored feature
    frame) is kept as stored."""
    if not drivers:
        return df
    out = df.copy()
    out.attrs = {}
    for d in drivers:
        col = f"drv:{driver_label(d)}"
        if col in out.columns:
            continue
        t = check_target(database, {**d, "kind": "forecast", "grain": "month"})
        s, _ = series(database, t, lag_days)
        label = col[4:]
        m = s[["period", "value", "available_at"]].rename(columns={"value": col, "available_at": f"drv_at:{label}"})
        out = out.merge(m, on="period", how="left")
        missing = out[col].isna()
        out[col] = out[col].ffill()
        out[f"drv_at:{label}"] = pd.to_datetime(out[f"drv_at:{label}"]).ffill()
        out[f"drv_filled:{label}"] = missing & out[col].notna()
    dcols = [c for c in out.columns if c.startswith("drv:")]
    complete = out[dcols].notna().all(axis=1).to_numpy()
    start = int(np.argmax(complete)) if complete.any() else len(out)
    out = out.iloc[start:].reset_index(drop=True)
    out.attrs["driver_uncovered_months"] = start
    return out


def driver_candidates(database: str, target: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    """Measures of other tables that move with the target month by month (|correlation|), as candidate drivers: the
    person chooses; nothing is used unless chosen. Each comes with its monthly points for an X-against-Y view."""
    ys, _ = series(database, target)
    if len(ys) < 12:
        return []
    yv = ys.set_index("period")["value"]
    cols = catalog_columns(database)
    tried, out = 0, []
    for table, meta in cols.items():
        if table == target["table"] or table.split(".")[0] in ("demo_meta",):
            continue
        cmeta = meta["columns"]
        date_cols = [c for c, m in cmeta.items() if is_date(m["type"])]
        nums = [c for c, m in cmeta.items() if is_numeric(m["type"]) and not c.endswith("_id") and c not in ("year", "month")]
        if not date_cols:
            continue
        dcol = date_cols[0]
        measures = nums[:3] + [None]  # a count of rows is a measure too
        for mcol in measures:
            if tried >= 40:
                break
            tried += 1
            daily = any(x in dcol for x in ("date", "day", "_on"))
            spec = {"table": table, "date_column": dcol, "measure_column": mcol, "aggregation": "count" if mcol is None else "sum",
                    "semantics": "flow", "per_day": bool(daily and mcol is not None and ("temp" in mcol or "kboe" in mcol or "headcount" in mcol)),
                    "unit": ""}
            if mcol and any(k in mcol for k in ("temp", "humidity", "headcount", "open_positions", "contractors", "rate", "pct")):
                spec["aggregation"] = "avg"
                spec["per_day"] = False
            try:
                xs, _ = series(database, check_target(database, {**spec, "kind": "forecast", "grain": "month"}))
            except Exception:  # noqa: BLE001 — a column that does not form a monthly series is skipped
                continue
            j = pd.concat([yv, xs.set_index("period")["value"].rename("x")], axis=1, join="inner").dropna()
            if len(j) < 12 or j["x"].std() == 0:
                continue
            r = float(np.corrcoef(j["x"], j["value"])[0, 1])
            label = f"{table.split('.')[-1].replace('_', ' ')} · {(mcol or 'number of rows').replace('_', ' ')}".capitalize()
            out.append({"label": label, "table": table, "date_column": dcol, "measure_column": mcol, "aggregation": spec["aggregation"],
                        "per_day": spec["per_day"], "semantics": "flow", "unit": "", "correlation": r,
                        "points": [{"period": p.date().isoformat(), "x": float(x), "y": float(y)} for p, x, y in zip(j.index, j["x"], j["value"])]})
    out.sort(key=lambda d: -abs(d["correlation"]))
    return out[:limit]
