"""Real market prices from public sources, the inputs the daily feed is linked to.

Fetched without keys from FRED (St. Louis Fed, the published CSV of each series) and the ECB reference rates (via
frankfurter.app), stored in ``platform_store.feed_market_observation`` with the URL each value came from. A day the
internet is not reachable, the feed uses the last stored value and the run says the price is stale.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Series:
    key: str
    label: str
    unit: str
    url: str  # with {start} for the first date asked


SERIES: dict[str, Series] = {
    s.key: s
    for s in (
        Series("brent", "Brent crude, Europe spot", "USD/bbl",
               "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU&cosd={start}"),
        Series("henry_hub", "Henry Hub natural gas spot", "USD/MMBtu",
               "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DHHNGSP&cosd={start}"),
        Series("diesel", "US on-highway diesel, retail (weekly)", "USD/gal",
               "https://fred.stlouisfed.org/graph/fredgraph.csv?id=GASDESW&cosd={start}"),
        Series("sofr", "Secured Overnight Financing Rate", "%",
               "https://fred.stlouisfed.org/graph/fredgraph.csv?id=SOFR&cosd={start}"),
        Series("eurusd", "EUR/USD, ECB reference rate", "USD per EUR",
               "https://api.frankfurter.app/{start}..?from=EUR&to=USD"),
    )
}

DDL = """
CREATE TABLE IF NOT EXISTS feed_market_observation (
    series text NOT NULL, obs_date date NOT NULL, value numeric(14, 6) NOT NULL, unit text NOT NULL,
    source_url text NOT NULL, fetched_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (series, obs_date));
"""


def _get(url: str) -> bytes:
    # FRED answers the default client and times out on a custom User-Agent
    with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310 — fixed https URLs above
        return r.read()


def parse(series: Series, body: bytes) -> list[tuple[date, float]]:
    """The (date, value) pairs of one response; blanks and FRED's '.' (no trading) are skipped."""
    out: list[tuple[date, float]] = []
    if series.key == "eurusd":
        for d, rates in (json.loads(body).get("rates") or {}).items():
            if "USD" in rates:
                out.append((date.fromisoformat(d), float(rates["USD"])))
        return sorted(out)
    for row in list(csv.reader(io.StringIO(body.decode())))[1:]:
        if len(row) == 2 and row[1] not in ("", "."):
            out.append((date.fromisoformat(row[0]), float(row[1])))
    return out


def fetch(conn: Any, start: date) -> dict[str, str]:
    """Fetch every series from *start* and store it. Returns per series 'ok (n)' or the error."""
    conn.execute(DDL)
    status: dict[str, str] = {}
    for s in SERIES.values():
        url = s.url.format(start=(start - timedelta(days=14)).isoformat())
        try:
            rows = parse(s, _get(url))
        except Exception as exc:  # noqa: BLE001 — offline: the last stored value is used
            logger.warning("market series %s not fetched: %s", s.key, exc)
            status[s.key] = f"not fetched: {str(exc)[:120]}"
            continue
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO feed_market_observation (series, obs_date, value, unit, source_url) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (series, obs_date) DO UPDATE SET value = EXCLUDED.value, "
                "source_url = EXCLUDED.source_url, fetched_at = now()",
                [(s.key, d, v, s.unit, url) for d, v in rows],
            )
        status[s.key] = f"ok ({len(rows)})"
    return status


class Prices:
    """The stored observations; ``on(series, day)`` is the last published value on or before *day*."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._by: dict[str, list[tuple[date, float]]] = {}
        for r in rows:
            self._by.setdefault(r["series"], []).append((r["obs_date"], float(r["value"])))
        for v in self._by.values():
            v.sort()

    @classmethod
    def load(cls, conn: Any) -> Prices:
        conn.execute(DDL)
        return cls(conn.execute("SELECT series, obs_date, value FROM feed_market_observation").fetchall())

    def on(self, series: str, day: date) -> float:
        obs = [v for d, v in self._by.get(series, []) if d <= day] or [v for _, v in self._by.get(series, [])[:1]]
        if not obs:
            raise LookupError(f"no {series} price stored; the market fetch has not succeeded yet")
        return obs[-1]

    def latest(self) -> list[dict[str, Any]]:
        return [
            {"series": k, "label": SERIES[k].label, "unit": SERIES[k].unit, "date": v[-1][0].isoformat(),
             "value": v[-1][1], "points": [{"date": d.isoformat(), "value": x} for d, x in v[-60:]]}
            for k, v in self._by.items() if k in SERIES and v
        ]
