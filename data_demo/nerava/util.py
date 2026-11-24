"""Deterministic randomness, calendar helpers, money rounding and checksums."""

from __future__ import annotations

import calendar
import hashlib
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

_SEED = 20261113


def set_seed(seed: int) -> None:
    global _SEED
    _SEED = int(seed)


def rnd(*keys: Any) -> float:
    """A uniform float in [0, 1) fixed by the seed and the keys (order-independent of call order)."""
    h = hashlib.blake2b(repr((_SEED,) + keys).encode(), digest_size=8).digest()
    return int.from_bytes(h, "big") / 2**64


def rnorm(*keys: Any) -> float:
    """A standard-normal draw fixed by the seed and the keys (Box-Muller on two hashed uniforms)."""
    u1 = max(rnd(*keys, "a"), 1e-12)
    u2 = rnd(*keys, "b")
    return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)


def rint(lo: int, hi: int, *keys: Any) -> int:
    return lo + int(rnd(*keys) * (hi - lo + 1))


def pick(seq: list[Any], *keys: Any) -> Any:
    return seq[int(rnd(*keys) * len(seq))]


def days(start: date, end: date) -> Iterator[date]:
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def month_start(d: date) -> date:
    return d.replace(day=1)


def month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def months(start: date, end: date) -> list[date]:
    out, d = [], month_start(start)
    while d <= end:
        out.append(d)
        d = add_months(d, 1)
    return out


def period(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def ndays(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def is_weekday(d: date) -> bool:
    return d.weekday() < 5


def ts(d: date, hour: int = 6, minute: int = 0) -> str:
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cents(x: float) -> int:
    """Round a currency amount to integer cents, half away from zero."""
    return int(math.floor(abs(x) * 100 + 0.5)) * (1 if x >= 0 else -1)


def rhalf(x: float) -> int:
    """Round half away from zero (matches SQL ROUND), unlike Python's banker's rounding."""
    return int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1)


def money(c: int) -> float:
    return round(c / 100.0, 2)


def split_int(total: int, weights: list[float]) -> list[int]:
    """Largest-remainder split of an integer total by weights; the parts always sum to total."""
    if not weights:
        return []
    sw = sum(weights) or 1.0
    raw = [total * w / sw for w in weights]
    parts = [int(math.floor(r)) if total >= 0 else int(math.ceil(r)) for r in raw]
    rem = total - sum(parts)
    order = sorted(range(len(raw)), key=lambda i: -(abs(raw[i] - parts[i])))
    step = 1 if rem > 0 else -1
    for i in order[: abs(rem)]:
        parts[i] += step
    return parts


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def stable_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, default=str, separators=(",", ":"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def chunked(it: Iterable[Any], n: int) -> Iterator[list[Any]]:
    buf: list[Any] = []
    for x in it:
        buf.append(x)
        if len(buf) >= n:
            yield buf
            buf = []
    if buf:
        yield buf
