"""Relative periods in a chat data question, resolved against the organisation's data, not today's calendar.

"Last week", "last month", "this quarter", "yesterday", "YTD" mean the latest periods *of the data*: the as-of date
is the last day with data, the same as-of date the dashboards use (``packs/dashboards.py``: the module's
``asof_sql``). Today's date is never used for them, because demo and month-end data end before today and a window
after the last data date returns zeros that are not real.

* :func:`resolve` turns the relative phrase into concrete dates (in code, before any model runs); the chat route
  hands those dates to the SQL agent as authoritative evidence and states the period at the top of the answer.
* :func:`explicit_after` finds a named period (``November 2026``, ``Q1 2027``, ``2026-11-05``) that starts after the
  last data date: the chat says the data ends earlier instead of running a query that can only return zeros.
* :func:`window_after_data` is the backstop on the answer: an all-zero (or empty) result from a query whose window
  lies after the last data date (a date literal after it, or ``CURRENT_DATE`` while today is after it) is never
  shown as real zeros.
"""

from __future__ import annotations

import calendar
import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

logger = logging.getLogger(__name__)

_MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_MONTHS_NL = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
_MONTH_NAMES_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                   "October", "November", "December"]  # fmt: skip
_MONTH_NAMES_NL = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
                   "oktober", "november", "december"]  # fmt: skip


@dataclass(frozen=True)
class Period:
    """A resolved period: the words it came from, its first and last day, and its name (en / nl)."""

    kind: str  # day | week | month | quarter | year | ytd | mtd | qtd | rolling
    phrase: str
    start: date
    end: date
    name_en: str
    name_nl: str

    def name(self, lang: str) -> str:
        return self.name_nl if lang == "nl" else self.name_en


# --------------------------------------------------------------------------- formatting


def fmt_day(d: date, lang: str = "en") -> str:
    months = _MONTHS_NL if lang == "nl" else _MONTHS_EN
    return f"{d.day} {months[d.month - 1]} {d.year}"


def fmt_range(start: date, end: date, lang: str = "en") -> str:
    """``25–31 Oct 2026``; ``29 Sep – 5 Oct 2026``; ``28 Dec 2025 – 3 Jan 2026``; one day as ``31 Oct 2026``."""
    months = _MONTHS_NL if lang == "nl" else _MONTHS_EN
    if start == end:
        return fmt_day(end, lang)
    if start.year == end.year and start.month == end.month:
        return f"{start.day}–{end.day} {months[end.month - 1]} {end.year}"
    if start.year == end.year:
        return f"{start.day} {months[start.month - 1]} – {end.day} {months[end.month - 1]} {end.year}"
    return f"{fmt_day(start, lang)} – {fmt_day(end, lang)}"


def _month_name(d: date, lang: str) -> str:
    return f"{(_MONTH_NAMES_NL if lang == 'nl' else _MONTH_NAMES_EN)[d.month - 1]} {d.year}"


# --------------------------------------------------------------------------- calendar helpers


def _month_end(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def _month_start(d: date, back: int = 0) -> date:
    y, m = d.year, d.month - back
    while m < 1:
        y, m = y - 1, m + 12
    return date(y, m, 1)


def _quarter_start(d: date) -> date:
    return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)


def _quarter_end(d: date) -> date:
    q = _quarter_start(d)
    return _month_end(date(q.year, q.month + 2, 1))


# --------------------------------------------------------------------------- resolving relative periods

_N = r"(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|twelve|twee|drie|vier|vijf|zes|zeven|acht|negen|tien|twaalf)"
_NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "twelve": 12, "twee": 2, "drie": 3, "vier": 4, "vijf": 5, "zes": 6, "zeven": 7, "acht": 8, "negen": 9,
        "tien": 10, "twaalf": 12}  # fmt: skip

# order matters: the more specific phrase first
_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("rolling_days", re.compile(rf"\b(?:last|past|previous|afgelopen|laatste)\s+{_N}\s+(?:days|dagen)\b")),
    ("rolling_weeks", re.compile(rf"\b(?:last|past|previous|afgelopen|laatste)\s+{_N}\s+(?:weeks|weken)\b")),
    ("rolling_months", re.compile(rf"\b(?:last|past|previous|afgelopen|laatste)\s+{_N}\s+(?:months|maanden)\b")),
    ("ytd", re.compile(r"\b(?:ytd|year[- ]to[- ]date|so far this year|this year so far|dit jaar tot nu|tot nu toe dit jaar)\b")),
    ("qtd", re.compile(r"\b(?:qtd|quarter[- ]to[- ]date)\b")),
    ("mtd", re.compile(r"\b(?:mtd|month[- ]to[- ]date)\b")),
    ("last_week", re.compile(r"\b(?:last|previous|past|prior)\s+week(?:'?s)?\b|\b(?:vorige|afgelopen)\s+week\b|\bweek\s+ervoor\b")),
    ("this_week", re.compile(r"\bthis\s+week(?:'?s)?\b|\bdeze\s+week\b")),
    ("last_month", re.compile(r"\b(?:last|previous|past|prior)\s+month(?:'?s)?\b|\b(?:vorige|afgelopen)\s+maand\b")),
    ("this_month", re.compile(r"\bthis\s+month(?:'?s)?\b|\bdeze\s+maand\b")),
    ("last_quarter", re.compile(r"\b(?:last|previous|past|prior)\s+quarter(?:'?s)?\b|\b(?:vorig|afgelopen)\s+kwartaal\b")),
    ("this_quarter", re.compile(r"\bthis\s+quarter(?:'?s)?\b|\bdit\s+kwartaal\b")),
    ("last_year", re.compile(r"\b(?:last|previous|past|prior)\s+year(?:'?s)?\b|\b(?:vorig|afgelopen)\s+jaar\b")),
    ("this_year", re.compile(r"\bthis\s+year(?:'?s)?\b|\bdit\s+jaar\b")),
    ("yesterday", re.compile(r"\b(?:yesterday(?:'?s)?|gisteren)\b")),
    ("today", re.compile(r"\b(?:today(?:'?s)?|vandaag)\b")),
]


def resolve(question: str, asof: date | None) -> Period | None:
    """The first relative period in *question*, resolved against the data's *asof* date; None if there is none.

    The as-of date is the last day with data and counts as complete. "Last week" is the last seven days of data
    (ending on the as-of date); "last month / quarter / year" is the latest *complete* one (the as-of date's own when
    the as-of date closes it, else the one before); "this ..." and "... to date" run from its start to the as-of
    date; "yesterday" and "today" are the last day of data.
    """
    if asof is None or not question:
        return None
    text = " ".join(question.lower().replace("’", "'").split())
    for kind, pat in _RULES:
        m = pat.search(text)
        if m:
            return _build(kind, m, asof)
    return None


def _num(raw: str) -> int:
    return int(raw) if raw.isdigit() else _NUM.get(raw, 1)


def _build(kind: str, m: re.Match[str], a: date) -> Period:  # noqa: PLR0911, PLR0912
    phrase = m.group(0)
    if kind == "rolling_days":
        n = max(1, _num(m.group(1)))
        s = a - timedelta(days=n - 1)
        return Period("rolling", phrase, s, a, f"Last {n} days of data", f"Laatste {n} dagen met data")
    if kind == "rolling_weeks":
        n = max(1, _num(m.group(1)))
        s = a - timedelta(days=7 * n - 1)
        return Period("rolling", phrase, s, a, f"Last {n} weeks of data", f"Laatste {n} weken met data")
    if kind == "rolling_months":
        n = max(1, _num(m.group(1)))
        end = a if a == _month_end(a) else _month_start(a) - timedelta(days=1)
        s = _month_start(end, n - 1)
        return Period("rolling", phrase, s, end, f"Last {n} complete months of data",
                      f"Laatste {n} volledige maanden met data")  # fmt: skip
    if kind in ("last_week", "this_week"):
        s = a - timedelta(days=6)
        return Period("week", phrase, s, a, "Last week of data", "Laatste week met data")
    if kind == "last_month":
        end = a if a == _month_end(a) else _month_start(a) - timedelta(days=1)
        s = _month_start(end)
        return Period("month", phrase, s, end, f"Latest complete month of data ({_month_name(s, 'en')})",
                      f"Laatste volledige maand met data ({_month_name(s, 'nl')})")  # fmt: skip
    if kind in ("this_month", "mtd"):
        s = _month_start(a)
        return Period("mtd", phrase, s, a, f"Month to date of the data ({_month_name(s, 'en')})",
                      f"Maand tot nu in de data ({_month_name(s, 'nl')})")  # fmt: skip
    if kind == "last_quarter":
        end = a if a == _quarter_end(a) else _quarter_start(a) - timedelta(days=1)
        s = _quarter_start(end)
        q = (s.month - 1) // 3 + 1
        return Period("quarter", phrase, s, end, f"Latest complete quarter of data (Q{q} {s.year})",
                      f"Laatste volledige kwartaal met data (Q{q} {s.year})")  # fmt: skip
    if kind in ("this_quarter", "qtd"):
        s = _quarter_start(a)
        q = (s.month - 1) // 3 + 1
        return Period("qtd", phrase, s, a, f"Quarter to date of the data (Q{q} {s.year})",
                      f"Kwartaal tot nu in de data (Q{q} {s.year})")  # fmt: skip
    if kind == "last_year":
        end = a if (a.month, a.day) == (12, 31) else date(a.year - 1, 12, 31)
        s = date(end.year, 1, 1)
        return Period("year", phrase, s, end, f"Latest complete year of data ({s.year})",
                      f"Laatste volledige jaar met data ({s.year})")  # fmt: skip
    if kind in ("this_year", "ytd"):
        s = date(a.year, 1, 1)
        return Period("ytd", phrase, s, a, f"Year to date of the data ({a.year})", f"Jaar tot nu in de data ({a.year})")
    # yesterday / today: the last day with data
    return Period("day", phrase, a, a, "Last day of data", "Laatste dag met data")


def evidence(period: Period, asof: date) -> str:
    """The authoritative time-window rule handed to the SQL agent (dates computed here, not by a model)."""
    return (
        f"Time window (resolved by the application against the data, not against today's date): the data runs to "
        f"{asof.isoformat()} (the as-of date, the last day with data). In this question '{period.phrase}' means "
        f"{period.start.isoformat()} to {period.end.isoformat()} inclusive. Filter the question's date column with "
        f">= DATE '{period.start.isoformat()}' AND <= DATE '{period.end.isoformat()}'. Do NOT use CURRENT_DATE, "
        f"NOW(), CURRENT_TIMESTAMP or today's date for this window."
    )


def note(period: Period, asof: date, lang: str) -> str:
    """The line that opens the answer: which period it used and where the data ends."""
    rng = fmt_range(period.start, period.end, lang)
    if lang == "nl":
        return f"*{period.name_nl}: {rng}* (de data loopt tot en met {fmt_day(asof, 'nl')})."
    return f"*{period.name_en}: {rng}* (the data runs to {fmt_day(asof, 'en')})."


# --------------------------------------------------------------------------- named periods after the data

_MONTH_WORDS = {
    **{n.lower(): i + 1 for i, n in enumerate(_MONTH_NAMES_EN)},
    **{n.lower()[:3]: i + 1 for i, n in enumerate(_MONTH_NAMES_EN)},
    **{n: i + 1 for i, n in enumerate(_MONTH_NAMES_NL)},
    "sept": 9, "mrt": 3, "okt": 10, "mei": 5,
}  # fmt: skip
_MONTH_YEAR = re.compile(r"\b(" + "|".join(sorted(_MONTH_WORDS, key=len, reverse=True)) + r")\.?\s+(20\d\d)\b")
_QUARTER_YEAR = re.compile(r"\bq([1-4])\s*(?:of\s+|van\s+)?'?(20\d\d)\b")
_ISO = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
_YEAR_ONLY = re.compile(r"\b(?:in|for|voor|over|van|of|year|jaar|fy)\s+(20\d\d)\b")


def explicit_after(question: str, asof: date | None) -> tuple[Period, Period] | None:
    """A named period in *question* that starts after the last data date, and the latest complete one like it.

    Returns (the named period, the latest complete period of the same kind) or None. Only a period
    that lies entirely after the data counts: a quarter or year that started before the as-of date has data.
    """
    if asof is None or not question:
        return None
    text = " ".join(question.lower().split())
    found: list[Period] = []
    for m in _MONTH_YEAR.finditer(text):
        s = date(int(m.group(2)), _MONTH_WORDS[m.group(1)], 1)
        found.append(Period("month", m.group(0), s, _month_end(s), _month_name(s, "en"), _month_name(s, "nl")))
    for m in _QUARTER_YEAR.finditer(text):
        q, y = int(m.group(1)), int(m.group(2))
        s = date(y, 3 * q - 2, 1)
        found.append(Period("quarter", m.group(0), s, _quarter_end(s), f"Q{q} {y}", f"Q{q} {y}"))
    for m in _ISO.finditer(text):
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
        found.append(Period("day", m.group(0), d, d, fmt_day(d, "en"), fmt_day(d, "nl")))
    if not found:
        for m in _YEAR_ONLY.finditer(text):
            y = int(m.group(1))
            found.append(Period("year", m.group(0), date(y, 1, 1), date(y, 12, 31), str(y), str(y)))
    if not found or any(p.start <= asof for p in found):
        return None  # nothing named, or (part of) what is named has data: the query answers it
    p = min(found, key=lambda x: x.start)
    kind = {"day": "yesterday", "month": "last_month", "quarter": "last_quarter", "year": "last_year"}[p.kind]
    return p, _build(kind, re.match("", ""), asof)  # type: ignore[arg-type]


def after_data_reply(named: Period, latest: Period, asof: date, lang: str) -> str:
    """The answer to a question about a period after the data: no zeros, the data's end and what to ask instead."""
    rng = fmt_range(latest.start, latest.end, lang)
    low_en, low_nl = latest.name_en[:1].lower() + latest.name_en[1:], latest.name_nl[:1].lower() + latest.name_nl[1:]
    if lang == "nl":
        return (
            f"De data loopt tot en met *{fmt_day(asof, 'nl')}*, dus voor {named.name_nl} zijn er nog geen cijfers. "
            f"Een query over die periode zou nullen geven die niet echt zijn, dus die heb ik niet uitgevoerd. "
            f"De meest recente volledige periode is *{low_nl}: {rng}*. Vraag daarnaar en ik beantwoord het."
        )
    return (
        f"The data runs to *{fmt_day(asof, 'en')}*, so there are no figures for {named.name_en} yet. A query over that "
        f"period would only return zeros that are not real, so I did not run one. The latest complete period is "
        f"*{low_en}: {rng}*. Ask for that and I will answer it."
    )


# --------------------------------------------------------------------------- the backstop on an answer

_NOW_SQL = re.compile(r"\b(current_date|current_timestamp|now\s*\(|getdate\s*\(|sysdate|today\s*\()", re.I)
_DATE_LIT = re.compile(r"'(20\d\d)-(\d\d)-(\d\d)")


def _records(value: Any) -> list[dict[str, Any]] | None:
    """The executed result as records (the chat's stored format), or None when it cannot be read."""
    from auto_ontology.server.chat.helpers import stringify_sql_response  # noqa: PLC0415

    raw = stringify_sql_response(value)
    if raw is None:
        return []
    try:
        v: Any = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if isinstance(v, list) and len(v) == 1 and isinstance(v[0], str):
        try:
            v = json.loads(v[0])
        except (TypeError, ValueError):
            return None
    if isinstance(v, list) and all(isinstance(r, dict) for r in v):
        return v
    return None


def all_zero(value: Any) -> bool:
    """Whether an executed result holds no figure at all: no rows, or only zeros and empties in its numbers."""
    rows = _records(value)
    if rows is None:
        return False
    if not rows:
        return True
    numbers = [v for r in rows for v in r.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    empties = [v for r in rows for v in r.values() if v is None]
    if numbers:
        return all(n == 0 for n in numbers)
    return bool(empties) and len(rows) == 1  # one row of empty aggregates (SUM over nothing)


def window_after_data(sql: str | None, result: Any, asof: date | None, today: date | None = None) -> bool:
    """Whether an all-zero result comes from a window after the last data date (so its zeros are not real)."""
    if asof is None or not sql or not all_zero(result):
        return False
    today = today or date.today()
    if _NOW_SQL.search(sql) and today > asof:
        return True
    lits = []
    for y, mo, d in _DATE_LIT.findall(sql):
        try:
            lits.append(date(int(y), int(mo), int(d)))
        except ValueError:
            continue
    # every date the query names (its window's bounds) is after the data: the window cannot hold data
    return bool(lits) and min(lits) > asof


def after_data_answer(asof: date, lang: str) -> str:
    if lang == "nl":
        return (
            f"De data loopt tot en met *{fmt_day(asof, 'nl')}*. De periode van deze vraag ligt daarna, dus de query gaf "
            f"alleen nullen, en dat zijn geen echte nullen. Vraag naar een periode tot en met {fmt_day(asof, 'nl')}, "
            f"bijvoorbeeld de laatste week met data ({fmt_range(asof - timedelta(days=6), asof, 'nl')})."
        )
    return (
        f"The data runs to *{fmt_day(asof, 'en')}*. The period of this question lies after that, so the query only "
        f"returned zeros, and they are not real zeros. Ask for a period up to {fmt_day(asof, 'en')}, for example the "
        f"last week of data ({fmt_range(asof - timedelta(days=6), asof, 'en')})."
    )


# --------------------------------------------------------------------------- the organisation's as-of date

_cache: dict[str, tuple[float, date | None]] = {}
_lock = threading.Lock()
TTL = 300.0


def asof_for(user_id: str | None) -> date | None:
    """The as-of date of the person's organisation: the dashboards' (last day with data); None when unknown."""
    if not user_id:
        return None
    try:
        from auto_ontology.server import tenancy  # noqa: PLC0415

        tenant = tenancy.for_user(user_id)
    except Exception:  # noqa: BLE001
        logger.warning("as-of date: organisation unreadable", exc_info=True)
        return None
    if tenant is None:
        return None
    with _lock:
        hit = _cache.get(tenant.tenant_id)
    if hit and time.monotonic() - hit[0] < TTL:
        return hit[1]
    value: date | None = None
    try:
        from auto_ontology.server.packs import dashboards  # noqa: PLC0415

        pack = dashboards.pack_for(tenant)
        value = dashboards._asof(tenant, pack)  # noqa: SLF001 — the same as-of the dashboards show
    except Exception:  # noqa: BLE001 — no dashboards or no dates: the question runs as before
        logger.info("as-of date unavailable for %s", tenant.tenant_id, exc_info=True)
    with _lock:
        _cache[tenant.tenant_id] = (time.monotonic(), value)
    return value
