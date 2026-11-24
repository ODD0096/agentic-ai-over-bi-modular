"""The one figure check for AI-written text: every figure the model writes must be a figure of the evidence.

A figure is read with everything that makes it a figure, not just its digits:

* its **sign** — written (``+``, ``-``, ``−``) or said by a direction word right next to it ("rose 10.3%",
  "fell by $2.1M", "0.8 pp higher", "a 4.2% decline"); "fell *to* $12.35M" names a level, not a change;
* its **unit** — percent, percentage points, basis points, a multiple (``×3.1``, ``3.1x``) or a currency
  (``$`` and ``USD`` are the same currency);
* its **scale** — K, M, B, bn, mn, thousand, million, billion;
* its **precision** — the digits as written.

A text figure is grounded only when the evidence holds the same value with a compatible unit. The text may round an
evidence figure to fewer digits ("$13M" for "$13.4M"), never write more digits than the evidence, and never change
unit or scale ("$4.2M" is not "4.2%", "$12.35B" is not "$12.35M"). A bare integer of one significant digit
("3") is never a rounding: it must be in the evidence as written, or be the count of a list the caller names.
A text figure without a unit may stand for an evidence figure with one ("13.4 million" for "$13.4M"); percent and
percentage points never stand for each other. When both sides carry a sign or a direction they must agree; when
either side has none, no failure is invented.

Number words for quantities ("three", "twelve percent", "a dozen", "doubled", "halved") are figures too: they pass
only when the evidence holds the same word or the equivalent figure.

Dates and periods (``2026``, ``31 Mar 2026``, ``Q4``, ``FY2027``, ``H1``, ISO dates) are dates, not figures, but only
when the same date or period is in the evidence. The digits inside an evidence date never ground a text figure.
Other tokens with digits glued to letters (``A320``, ``SGB-104``, ``12-month``, ``3rd``) are identifiers: they must
appear in the evidence as written. Zero-padded list markers (``01``, ``02``) are not figures.

Callers pass the evidence as text (only the facts, never the calculation notes), optionally with structured values
(a table's raw numbers with their unit), the counts of the lists the evidence holds, and fixed domain labels
(e.g. "Stage 2", "12-month") that are words, not figures.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Iterable

__all__ = ["Allowed", "Figure", "Evidence", "parse", "ungrounded", "grounded"]

# ---------------------------------------------------------------------------------------------------- vocabulary

CURRENCY_CODES = ("USD", "EUR", "GBP", "AED", "SAR", "QAR", "KWD", "OMR", "BHD", "EGP", "JPY", "CHF", "CAD", "AUD",
                  "INR", "CNY", "NOK", "SEK", "DKK", "ZAR", "SGD", "HKD")
SYMBOLS = {"US$": "USD", "$": "USD", "€": "EUR", "£": "GBP"}
_CODES = "|".join(CURRENCY_CODES)

SCALES = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "mln": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9,
          "billion": 1e9, "trillion": 1e12, "tn": 1e12}

MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), start=1)}
_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
          r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")

UNITS_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19,
}
TENS_WORDS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
              "ninety": 90}
BIG_WORDS = {"dozen": 12, "hundred": 100, "thousand": 1e3, "million": 1e6, "billion": 1e9}
# change words: (percent change, multiple)
CHANGE_WORDS = {"doubl": (100.0, 2.0), "twice": (100.0, 2.0), "tripl": (200.0, 3.0), "quadrupl": (300.0, 4.0),
                "halv": (-50.0, 0.5)}

_UP = (r"rose|rise|rises|risen|rising|increased?|increases|increasing|grew|grow|grows|growing|gained?|gains|"
       r"climbed?|climbs|jumped?|jumps|up|higher|more|added|adds|widened|expanded")
_DOWN = (r"fell|fall|falls|fallen|falling|decreased?|decreases|decreasing|declined?|declines|declining|dropped|"
         r"drops?|down|lower|less|shrank|shrunk|shrinks|contracted|slipped|slid|dipped|dips|lost|narrowed|reduced|"
         r"cut")
_BEFORE = re.compile(rf"\b(?:(?P<up>{_UP})|(?P<down>{_DOWN}))\s+(?:by\s+|of\s+)?"
                     r"(?:(?:about|nearly|almost|some|around|roughly|just|over|under|a|an)\s+)?$", re.I)
_AFTER = re.compile(r"^\s+(?:(?P<up>higher|up|more|increase|increases|rise|gain|growth|jump|uplift)|"
                    r"(?P<down>lower|down|less|decrease|decreases|fall|drop|decline|reduction|loss|contraction))\b",
                    re.I)

STAGES = re.compile(r"(?<![\w-])stages?\s+[1-3](?:\s*(?:,|and|or|&|to|-|–|/)\s*(?:stage\s+)?[1-3](?![\w%]|\.\d))*(?![\w%]|\.\d)", re.I)

# ---------------------------------------------------------------------------------------------------- figures


@dataclass
class Figure:
    """One figure as written: absolute value in base units, unit, sign (+1/-1/None), resolution and precision."""

    raw: str
    value: float
    unit: str | None = None
    sign: int | None = None
    res: float = 0.0  # the step of the last written digit, in base units (0 = exact)
    sig: int = 99  # significant digits as written
    scaled: bool = False
    alts: list["Figure"] = field(default_factory=list)  # equivalent readings (e.g. "doubled": +100% or ×2)


@dataclass
class _Parsed:
    figures: list[Figure] = field(default_factory=list)
    years: list[tuple[Figure, str]] = field(default_factory=list)  # plain 2000-2099 integers: a date or a figure
    dates: list[tuple[str, list[set[str]]]] = field(default_factory=list)  # raw, alternative key sets
    idents: list[str] = field(default_factory=list)
    words: list[tuple[str, str, list[Figure]]] = field(default_factory=list)  # raw, stem, equivalent figures


def _norm(text: str) -> str:
    # same length replacements, so positions stay valid
    return (text or "").replace("−", "-").replace(" ", " ").replace(" ", " ").replace(" ", " ") \
        .replace("٪", "%")


def _blank(text: str, s: int, e: int) -> str:
    return text[:s] + " " * (e - s) + text[e:]


def _year(y: str) -> str:
    return y if len(y) == 4 else ("20" + y)


def _dates(text: str) -> tuple[str, list[tuple[str, list[set[str]]]]]:
    """Take the dates and periods out of the text: (text with them blanked, [(raw, alternative key sets)])."""
    out: list[tuple[str, list[set[str]]]] = []

    def take(pattern: str, keys) -> None:  # noqa: ANN001
        nonlocal text
        for m in list(re.finditer(pattern, text, re.I)):
            alts = keys(m)
            if alts:
                out.append((m.group(0).strip(), alts))
                text = _blank(text, m.start(), m.end())

    def mon(s: str) -> int:
        return MONTHS[s[:3].lower()]

    # ISO dates and ISO months
    take(r"(?<![\w.])(20\d\d|19\d\d)-(\d{2})-(\d{2})(?![\w]|\.\d)",
         lambda m: [{f"Y{m[1]}", f"Y{m[1]}M{int(m[2]):02d}", f"M{int(m[2]):02d}D{int(m[3]):02d}"}])
    take(r"(?<![\w.])(20\d\d)-(0[1-9]|1[0-2])(?![\w-]|\.\d)", lambda m: [{f"Y{m[1]}", f"Y{m[1]}M{m[2]}"}])
    # numeric day/month/year (either order)
    take(r"(?<![\w./])(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?![\w/])",
         lambda m: [{f"Y{_year(m[3])}", f"Y{_year(m[3])}M{int(a):02d}", f"M{int(a):02d}D{int(b):02d}"}
                    for a, b in ((m[2], m[1]), (m[1], m[2])) if 1 <= int(a) <= 12 and 1 <= int(b) <= 31])
    # 31 Mar 2026, 31 March
    take(rf"(?<![\w.])(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})\.?(?:,?\s+(\d{{4}}))?(?![\w])",
         lambda m: [{f"M{mon(m[2]):02d}D{int(m[1]):02d}"} | ({f"Y{m[3]}", f"Y{m[3]}M{mon(m[2]):02d}"} if m[3] else set())]
         if 1 <= int(m[1]) <= 31 else [])
    # March 31, 2026 / Mar 2026 / Mar 26 (a day or a two-digit year)
    take(rf"(?<![\w])({_MONTH})\.?\s+(\d{{4}})(?![\w]|\.\d)", lambda m: [{f"Y{m[2]}", f"Y{m[2]}M{mon(m[1]):02d}"}])
    take(rf"(?<![\w])({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?(?![\w%]|\.\d)",
         lambda m: ([{f"M{mon(m[1]):02d}D{int(m[2]):02d}"} | ({f"Y{m[3]}", f"Y{m[3]}M{mon(m[1]):02d}"} if m[3] else set())]
                    if 1 <= int(m[2]) <= 31 else [])
         + ([{f"Y20{int(m[2]):02d}", f"Y20{int(m[2]):02d}M{mon(m[1]):02d}"}] if not m[3] and len(m[2]) == 2 else []))
    # fiscal years, quarters and halves
    take(r"(?<![\w])FY\s?'?(\d{4}|\d{2})(?:\s?[/-]\s?(\d{2,4}))?(?![\w]|\.\d)",
         lambda m: [{f"FY{_year(m[1])}"} | ({f"FY{_year(m[2][-2:])}"} if m[2] else set())])
    take(r"(?<![\w])(Q[1-4]|H[12])(?:\s?(?:FY\s?)?'?(20\d\d|\d{2})(?![\w%]|\.\d))?(?![\w])",
         lambda m: [{m[1].upper()} | ({f"Y{_year(m[2])}", f"{m[1].upper()}Y{_year(m[2])}"} if m[2] else set())])
    take(r"(?<![\w])([1-4])Q\s?'?(\d{2}|20\d\d)?(?![\w])",
         lambda m: [{f"Q{m[1]}"} | ({f"Y{_year(m[2])}", f"Q{m[1]}Y{_year(m[2])}"} if m[2] else set())])
    return text, out


_NUMBER = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?![\d])")
_PREFIX_CUR = re.compile(rf"(?:(US\$|\$|€|£)|\b({_CODES})\s?)$")
_SUFFIX = re.compile(
    r"^(?P<scale>\s?(?:bn|mn|mln|tn|[kKMB])(?![A-Za-z])|m(?![A-Za-z])|\s(?:thousand|million|billion|trillion)\b)?"
    r"(?P<unit>\s?%|\s?(?:pp|ppt|pts?|p\.p\.)(?![A-Za-z])|\s(?:percentage points?|per ?cent|bps?|basis points?)\b"
    r"|bps?(?![A-Za-z])|[x×](?![A-Za-z\d])|\s(?:times)\b)?"
    rf"(?P<cur>\s(?:{_CODES})\b|\s(?:dollars?)\b)?")


def _sig(digits: str) -> int:
    d = digits.replace(",", "").replace(".", "").lstrip("0")
    return max(len(d), 1)


def _direction(text: str, start: int, end: int) -> int | None:
    m = _BEFORE.search(text[max(0, start - 48):start])
    if m:
        return 1 if m.group("up") else -1
    m = _AFTER.match(text[end:end + 24])
    if m:
        return 1 if m.group("up") else -1
    return None


def _number_words(text: str, out: _Parsed) -> str:
    units = "|".join(UNITS_WORDS)
    tens = "|".join(TENS_WORDS)
    pat = re.compile(rf"(?<![\w-])(?:(?P<t>{tens})(?:-(?P<tu>{units}))?|(?P<u>{units})|(?P<big>dozen|hundred|thousand|million|billion)s?)"
                     r"(?P<pct>\s+(?:percent|per cent|percentage points?))?(?![\w-])", re.I)
    for m in list(pat.finditer(text)):
        low = m.group(0).lower()
        before = text[max(0, m.start() - 8):m.start()].lower()
        if m.group("u") and m.group("u").lower() == "one" and not m.group("pct"):
            # "one" is mostly a determiner or pronoun ("reliance on one trader", "not one bad month", "one of the");
            # it is read as a figure only with a unit ("one percent")
            continue
        if m.group("big") and re.search(r"(\d\s*|\bper\s+)$", before):
            continue  # "13.4 million": a scale, read with its number; "per thousand boe": a unit
        if m.group("t"):
            v = TENS_WORDS[m.group("t").lower()] + (UNITS_WORDS[m.group("tu").lower()] if m.group("tu") else 0)
        elif m.group("u"):
            v = UNITS_WORDS[m.group("u").lower()]
        else:
            v = BIG_WORDS[m.group("big").lower()]
        unit = None
        if m.group("pct"):
            unit = "pp" if "point" in m.group("pct").lower() else "%"
        fig = Figure(m.group(0).strip(), float(v), unit, _direction(text, m.start(), m.end()), res=0.0,
                     sig=1 if unit is None else 2)
        out.words.append((m.group(0).strip(), re.sub(r"s$", "", low.split()[0]), [fig]))
        text = _blank(text, m.start(), m.end())
    for m in list(re.finditer(r"(?<![\w-])(doubl\w*|twice|tripl\w*|quadrupl\w*|halv\w*)(?![\w-])", text, re.I)):
        stem = next(k for k in CHANGE_WORDS if m.group(1).lower().startswith(k))
        pct, mult = CHANGE_WORDS[stem]
        alts = [Figure(m.group(1), abs(pct), "%", 1 if pct > 0 else -1, res=1.0, sig=2),
                Figure(m.group(1), mult, "x", None, res=0.1, sig=2)]
        out.words.append((m.group(1), stem, alts))
        text = _blank(text, m.start(), m.end())
    return text


def parse(text: str, labels: Iterable[str] = ()) -> _Parsed:
    """Read every figure, date, identifier and number word of a text."""
    out = _Parsed()
    t = _norm(text)
    # IFRS 9 stage names ("Stage 2", "Stages 1, 2 and 3") are names, not figures
    for m in list(STAGES.finditer(t)):
        t = _blank(t, m.start(), m.end())
    for lab in labels:
        for m in list(re.finditer(rf"(?<![\w-]){re.escape(lab)}(?![\w-])", t, re.I)):
            t = _blank(t, m.start(), m.end())
    t, out.dates = _dates(t)
    # identifiers: digits glued to letters (A320, SGB-104, 12-month, 3rd, CO2); x/× before a number is a multiple
    for m in list(re.finditer(r"(?<![\w$€£.,-])(?=[\w-]*\d)(?=[\w-]*[^\W\d_])[\w]+(?:-[\w]+)*", t)):
        tok = m.group(0)
        if re.fullmatch(r"[x×]\d[\d,]*(?:\.\d+)?", tok, re.I):
            continue
        if re.fullmatch(r"\d[\d,]*(?:\.\d+)?(?:bn|mn|mln|tn|[kKMBm]|pp|ppt|pts?|bps?|x)", tok):
            continue
        if re.fullmatch(r"0\d", tok):
            continue
        out.idents.append(tok)
        t = _blank(t, m.start(), m.end())
    t = _number_words(t, out)
    for m in _NUMBER.finditer(t):
        intpart, frac = m.group(1), m.group(2) or ""
        s, e = m.start(), m.end()
        # list markers: "01", "02"; "1." or "(1)" at the start of a line
        if re.fullmatch(r"0\d", intpart) and not frac:
            continue
        if not frac and re.match(r"^[.)]\s", t[e:e + 2]) and re.search(r"(^|\n)\s*\(?$", t[:s]):
            continue
        mant = float(intpart.replace(",", "") + frac)
        decimals = len(frac) - 1 if frac else 0
        suf = _SUFFIX.match(t[e:])
        scale_tok = (suf.group("scale") or "").strip() if suf else ""
        unit_tok = (suf.group("unit") or "").strip().lower() if suf else ""
        cur_tok = (suf.group("cur") or "").strip() if suf else ""
        end = e + (suf.end() if suf else 0)
        start = s
        cur = None
        pm = _PREFIX_CUR.search(t[max(0, s - 5):s])
        if pm:
            cur = SYMBOLS.get(pm.group(1)) if pm.group(1) else pm.group(2).upper()
            start = s - len(pm.group(0))
        if cur_tok:
            cur = "USD" if cur_tok.lower().startswith("dollar") else cur_tok.upper()
        if scale_tok == "m" and not cur:
            scale_tok = ""  # "12m": metres or months unless it is money
            end = e
        mult = SCALES.get(scale_tok.lower(), 1.0) if scale_tok else 1.0
        sign = None
        if start > 0 and t[start - 1] in "+-–" and (start < 2 or not (t[start - 2].isalnum() or t[start - 2] in ".,%")):
            sign = 1 if t[start - 1] == "+" else -1
            start -= 1
        if start > 0 and t[start - 1] in "x×" and (start < 2 or not t[start - 2].isalnum()):
            unit_tok, start = "x", start - 1
        unit: str | None = None
        if unit_tok:
            if unit_tok.startswith(("pp", "pt", "p.p", "percentage")):
                unit = "pp"
            elif unit_tok == "%" or "cent" in unit_tok:
                unit = "%"
            elif unit_tok.startswith(("bp", "basis")):
                unit = "bp"
            else:
                unit = "x"
        if cur and unit is None:
            unit = cur
        if sign is None:
            sign = _direction(t, start, end)
        raw = t[start:end].strip()
        fig = Figure(raw, mant * mult, unit, sign, res=(10 ** -decimals) * mult, sig=_sig(intpart + frac),
                     scaled=mult != 1.0)
        if (not frac and "," not in intpart and len(intpart) == 4 and 2000 <= mant <= 2099 and unit is None
                and mult == 1.0 and sign is None):
            out.years.append((fig, f"Y{intpart}"))
        else:
            out.figures.append(fig)
    return out


# ---------------------------------------------------------------------------------------------------- matching


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def _match(t: Figure, e: Figure, *, ignore_sign: bool = False) -> bool:
    if t.unit is not None and t.unit != e.unit:
        # a text figure without currency may not borrow one; with a unit it must be the evidence's unit
        return False
    if not ignore_sign and t.sign is not None and e.sign is not None and t.sign != e.sign:
        return False
    if _close(t.value, e.value):
        return True
    if t.sig < 2 and t.unit is None and not t.scaled:
        return False  # a one-digit bare number is never a rounding
    if t.res + 1e-12 < e.res * (1 - 1e-9):
        return False  # more digits than the evidence wrote
    return abs(t.value - e.value) <= t.res / 2 * (1 + 1e-9) + 1e-12


def list_counts(text: str) -> set[int]:
    """The number of items a paragraph lists: its sentences ("North Dome: 120,000. Wadi Sur: 80,500.")."""
    items = [x for x in re.split(r"(?<=\.)\s+", (text or "").strip()) if x.strip()]
    return {len(items)} if len(items) > 1 else set()


class Evidence:
    """What a text may quote: the figures, dates, identifiers and number words of the evidence."""

    def __init__(self, text: str = "", *, values: Iterable[Figure] = (), counts: Iterable[int] = (),
                 labels: Iterable[str] = ()) -> None:
        self.labels = tuple(labels)
        self.figures: list[Figure] = []
        self.dates: set[str] = set()
        self.idents: set[str] = set()
        self.stems: set[str] = set()
        self.counts = {int(c) for c in counts}
        self.add_text(text)
        self.figures.extend(values)

    def add_text(self, text: str) -> "Evidence":
        p = parse(text, self.labels)
        self.figures.extend(p.figures)
        for fig, key in p.years:
            self.figures.append(fig)
            self.dates.add(key)
        for _, alts in p.dates:
            for a in alts:
                self.dates |= a
        self.idents |= {i.lower() for i in p.idents}
        for _, stem, figs in p.words:
            self.stems.add(stem)
            self.figures.extend(figs)
        return self

    def add_value(self, value: float, unit: str | None = None, sign: int | None = None) -> "Evidence":
        """A raw number of a table (full precision), with its unit; sign when it is a change."""
        if value is None or isinstance(value, bool) or not math.isfinite(float(value)):
            return self
        unit = SYMBOLS.get(unit, unit) if unit else None
        self.figures.append(Figure(f"{value:g}", abs(float(value)), unit, sign, res=0.0))
        return self

    def has(self, t: Figure, *, ignore_sign: bool = False) -> bool:
        return any(_match(t, e, ignore_sign=ignore_sign) for e in self.figures)


class Allowed(set):
    """A set of legacy number strings that also carries the strict evidence (for callers that pass ``allowed`` sets
    around); ``ungrounded`` callers read ``.evidence``."""

    def __init__(self, items: Iterable[str] = (), *, evidence: Evidence | None = None) -> None:
        super().__init__(items)
        self.evidence = evidence if evidence is not None else Evidence()


def ungrounded(text: str, evidence: "str | Evidence", *, counts: Iterable[int] = (),
               labels: Iterable[str] = ()) -> list[str]:
    """The figures of ``text`` that the evidence does not hold, as written ("10.3% (wrong direction)" when only the
    direction differs). An empty list means every figure is grounded."""
    ev = evidence if isinstance(evidence, Evidence) else Evidence(evidence, labels=labels)
    labels = tuple(labels) or ev.labels
    cnt = ev.counts | {int(c) for c in counts}
    p = parse(text, labels)
    bad: list[str] = []

    def fig_ok(f: Figure) -> bool:
        if ev.has(f):
            return True
        return f.unit is None and not f.scaled and f.res == 1.0 and f.value in cnt

    for f in p.figures:
        if fig_ok(f):
            continue
        bad.append(f.raw + (" (wrong direction)" if ev.has(f, ignore_sign=True) else ""))
    for f, key in p.years:
        if key not in ev.dates and not fig_ok(f):
            bad.append(f.raw)
    for raw, alts in p.dates:
        if not any(a <= ev.dates for a in alts):
            bad.append(raw)
    for ident in p.idents:
        if ident.lower() not in ev.idents:
            bad.append(ident)
    for raw, stem, figs in p.words:
        if stem in ev.stems or any(fig_ok(f) for f in figs):
            continue
        bad.append(raw + (" (wrong direction)" if any(ev.has(f, ignore_sign=True) for f in figs) else ""))
    return sorted(dict.fromkeys(bad))


def grounded(text: str, evidence: "str | Evidence", **kw) -> bool:  # noqa: ANN003
    return not ungrounded(text, evidence, **kw)
