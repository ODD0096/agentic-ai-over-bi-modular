"""Normalise raw XBRL facts into canonical concept values per fiscal year.

Rules (spec K2 steps 5-7):

* **Annual facts only.** Forms ``10-K`` and ``10-K/A``. A duration fact counts when
  it spans one fiscal year (350-380 days); an instant fact counts when it falls on
  the company's fiscal year end (within 7 days, for 52/53-week years).
* **Fiscal year.** The calendar year in which the fiscal period ends (a period that
  ends on 1-7 January belongs to the year before). The ``fy`` field of a
  ``companyfacts`` row is the *filing's* fiscal year, not the period's, so it is
  kept as reported but never used to place a value.
* **Vintages.** Every filing that reports the same tag/unit/period is a vintage.
  The latest filed vintage is selected (an amendment on the same day wins); the
  older vintages are kept, unchanged, with whether the value changed. Nothing is
  overwritten.
* **Sign.** Values are kept as reported; the canonical sign is applied through the
  candidate's ``sign`` (capex payments are reported positive in
  ``PaymentsToAcquire*`` and stay positive as an outflow).
* **Currency and scale.** XBRL values are already in units (no scale). Monetary
  facts must be in the target currency (USD); another currency is converted only
  with an explicitly passed :class:`FxRate` (rate, date, source), else excluded
  with the reason.
* **Synthetic never mixes with real.** A company's rows must all carry the same
  ``synthetic`` flag as the company.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta
from typing import Any, Iterable, Mapping

from .catalog import CANONICAL_CONCEPTS, CanonicalConcept, TagCandidate
from .sec import RawFact

ANNUAL_FORMS = frozenset({"10-K", "10-K/A"})
SYNTHETIC_FORM = "SYNTHETIC-FY"
SYNTHETIC_TAXONOMY = "synthetic"
ANNUAL_MIN_DAYS = 350
ANNUAL_MAX_DAYS = 380
FYE_TOLERANCE_DAYS = 7
SELECTION_RULE = "latest_filed (10-K/A wins a same-day tie); older vintages kept"


class MixedPeerSetError(ValueError):
    """Real (SEC) and synthetic peer data were combined; they are never mixed."""


@dataclass(frozen=True)
class FxRate:
    """An explicit conversion rate: 1 unit of ``currency`` = ``rate`` target units."""

    currency: str
    rate: float
    rate_date: str
    source: str


# --------------------------------------------------------------------- periods


def parse_date(value: str) -> date:
    return date.fromisoformat(value[:10])


def fiscal_year_of(end: date) -> int:
    """The fiscal year a period ending on ``end`` belongs to."""
    if end.month == 1 and end.day <= FYE_TOLERANCE_DAYS:
        return end.year - 1
    return end.year


def is_annual_duration(start: str, end: str) -> bool:
    days = (parse_date(end) - parse_date(start)).days
    return ANNUAL_MIN_DAYS <= days <= ANNUAL_MAX_DAYS


def derive_fiscal_year_end(facts: Iterable[RawFact]) -> str | None:
    """MM-DD of the company's fiscal year end: the most frequent end of its annual
    10-K duration facts (ties broken by the latest date)."""
    counts: Counter[str] = Counter()
    latest: dict[str, str] = {}
    for f in facts:
        if f.start is None or f.form not in ANNUAL_FORMS | {SYNTHETIC_FORM}:
            continue
        if not is_annual_duration(f.start, f.end):
            continue
        mmdd = f.end[5:10]
        counts[mmdd] += 1
        latest[mmdd] = max(latest.get(mmdd, ""), f.end)
    if not counts:
        return None
    return max(counts, key=lambda k: (counts[k], latest[k]))


def _fye_date(year: int, mmdd: str) -> date:
    month, day = int(mmdd[:2]), int(mmdd[3:5])
    if month == 2 and day == 29:
        day = 28
    return date(year, month, day)


def is_fiscal_year_end_instant(instant: str, fiscal_year_end: str) -> bool:
    d = parse_date(instant)
    tolerance = timedelta(days=FYE_TOLERANCE_DAYS)
    return any(
        abs(d - _fye_date(y, fiscal_year_end)) <= tolerance for y in (d.year - 1, d.year, d.year + 1)
    )


def annual_fiscal_year(fact: RawFact, fiscal_year_end: str | None, *, synthetic: bool = False) -> int | None:
    """The fiscal year an annual fact belongs to, or None if it is not an annual fact."""
    allowed = {SYNTHETIC_FORM} if synthetic else ANNUAL_FORMS
    if fact.form not in allowed:
        return None
    if fact.start is not None:
        if not is_annual_duration(fact.start, fact.end):
            return None
    elif fiscal_year_end is None or not is_fiscal_year_end_instant(fact.end, fiscal_year_end):
        return None
    return fiscal_year_of(parse_date(fact.end))


# --------------------------------------------------------------------- results


@dataclass(frozen=True)
class Vintage:
    accn: str | None
    form: str | None
    filed: str | None
    value: int | float
    fy: int | None
    fp: str | None
    frame: str | None
    is_amendment: bool
    value_changed: bool  # differs from the previous vintage
    superseded: bool  # a later vintage exists


@dataclass(frozen=True)
class SelectedFact:
    """The selected vintage of one tag/unit/period, with its full history."""

    taxonomy: str
    tag: str
    unit: str
    value: int | float  # original, as reported
    normalized_value: float  # canonical sign, target currency
    period_type: str
    start: str | None
    end: str
    fiscal_year: int
    accn: str | None
    form: str | None
    filed: str | None
    fy: int | None
    fp: str | None
    frame: str | None
    vintages: tuple[Vintage, ...]
    selection_rule: str = SELECTION_RULE
    fx: dict[str, Any] | None = None

    @property
    def restated(self) -> bool:
        return any(v.value_changed for v in self.vintages[1:])

    def provenance(self) -> dict[str, Any]:
        return {
            "taxonomy": self.taxonomy,
            "tag": self.tag,
            "unit": self.unit,
            "value": self.value,
            "normalized_value": self.normalized_value,
            "period_type": self.period_type,
            "period_start": self.start,
            "period_end": self.end,
            "fiscal_year": self.fiscal_year,
            "accn": self.accn,
            "form": self.form,
            "filed": self.filed,
            "vintage_count": len(self.vintages),
            "restated": self.restated,
            "fx": self.fx,
        }


@dataclass(frozen=True)
class ConceptValue:
    concept: str
    fiscal_year: int
    value: float
    candidate: str  # label of the tag candidate used
    note: str | None
    facts: tuple[SelectedFact, ...]
    alternatives: tuple[str, ...] = ()  # other candidates that also had a value

    @property
    def tags(self) -> tuple[str, ...]:
        return tuple(f.tag for f in self.facts)


@dataclass
class NormalizedCompany:
    company_id: str
    name: str
    synthetic: bool
    fiscal_year_end: str | None
    currency: str
    review_status: str
    extraction_status: str
    source: dict[str, Any]
    values: dict[tuple[str, int], ConceptValue]
    fiscal_years: list[int]
    exclusions: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    selected: dict[tuple[str, str, int], SelectedFact] = field(default_factory=dict)

    def get(self, concept: str, fiscal_year: int) -> ConceptValue | None:
        return self.values.get((concept, fiscal_year))

    def tried(self, concept: str) -> list[str]:
        return [c.label for c in CANONICAL_CONCEPTS[concept].candidates]

    def history(self, tag: str, fiscal_year: int) -> tuple[Vintage, ...]:
        for (t, _unit, fy), fact in self.selected.items():
            if t == tag and fy == fiscal_year:
                return fact.vintages
        return ()


# ------------------------------------------------------------------- normalise


def _coerce(row: RawFact | Mapping[str, Any]) -> tuple[RawFact, Any]:
    if isinstance(row, RawFact):
        return row, None
    return RawFact.from_dict(row), row.get("synthetic")


def _build_vintages(rows: list[RawFact]) -> tuple[RawFact, tuple[Vintage, ...]]:
    by_accn: dict[Any, RawFact] = {}
    for f in sorted(rows, key=lambda f: (f.filed or "", f.form == "10-K/A", f.accn or "")):
        by_accn.setdefault(f.accn if f.accn is not None else (f.filed, f.value), f)
    ordered = list(by_accn.values())
    vintages = []
    previous: RawFact | None = None
    for i, f in enumerate(ordered):
        vintages.append(
            Vintage(
                accn=f.accn, form=f.form, filed=f.filed, value=f.value, fy=f.fy, fp=f.fp,
                frame=f.frame, is_amendment=bool(f.form and f.form.endswith("/A")),
                value_changed=previous is not None and previous.value != f.value,
                superseded=i < len(ordered) - 1,
            )
        )
        previous = f
    return ordered[-1], tuple(vintages)


def normalize_company(
    facts: Iterable[RawFact | Mapping[str, Any]],
    *,
    company: Mapping[str, Any],
    target_currency: str = "USD",
    fx_rates: Mapping[str, FxRate] | None = None,
    concepts: Mapping[str, CanonicalConcept] = CANONICAL_CONCEPTS,
) -> NormalizedCompany:
    synthetic = bool(company.get("synthetic", False))
    raw: list[RawFact] = []
    for row in facts:
        fact, row_flag = _coerce(row)
        if row_flag is not None and bool(row_flag) != synthetic:
            raise MixedPeerSetError(
                f"{company.get('company_id')}: a {'synthetic' if row_flag else 'real'} fact row "
                f"in a {'synthetic' if synthetic else 'real'} company"
            )
        raw.append(fact)

    fye = company.get("fiscal_year_end") or derive_fiscal_year_end(raw)
    fx_rates = dict(fx_rates or {})
    exclusions: list[dict[str, Any]] = []

    groups: dict[tuple, list[RawFact]] = defaultdict(list)
    fy_of_group: dict[tuple, int] = {}
    for f in raw:
        fy = annual_fiscal_year(f, fye, synthetic=synthetic)
        if fy is None:
            continue
        key = (f.taxonomy, f.concept, f.unit, f.start, f.end)
        groups[key].append(f)
        fy_of_group[key] = fy

    # (taxonomy, tag, unit, fiscal_year) -> the selected vintage
    selected: dict[tuple[str, str, str, int], tuple[RawFact, tuple[Vintage, ...]]] = {}
    for key, rows in groups.items():
        chosen, vintages = _build_vintages(rows)
        idx = (key[0], key[1], key[2], fy_of_group[key])
        current = selected.get(idx)
        if current is None or (chosen.filed or "") > (current[0].filed or ""):
            selected[idx] = (chosen, vintages)

    def _select(cand: TagCandidate, concept: CanonicalConcept, fy: int) -> list[SelectedFact] | None:
        taxonomy = SYNTHETIC_TAXONOMY if synthetic else cand.taxonomy
        out: list[SelectedFact] = []
        for tag, tag_sign in zip(cand.tags, cand.tag_signs):
            hit = None
            fx_info = None
            rate = 1.0
            if concept.monetary:
                hit = selected.get((taxonomy, tag, target_currency, fy))
                if hit is None:
                    for cur, fx in fx_rates.items():
                        hit = selected.get((taxonomy, tag, cur, fy))
                        if hit is not None:
                            rate = fx.rate
                            fx_info = asdict(fx)
                            break
            else:
                hit = selected.get((taxonomy, tag, concept.unit, fy))
            if hit is None:
                return None
            f, vintages = hit
            out.append(
                SelectedFact(
                    taxonomy=f.taxonomy, tag=f.concept, unit=f.unit, value=f.value,
                    normalized_value=float(f.value) * cand.sign * tag_sign * rate,
                    period_type=f.period_type, start=f.start, end=f.end, fiscal_year=fy,
                    accn=f.accn, form=f.form, filed=f.filed, fy=f.fy, fp=f.fp, frame=f.frame,
                    vintages=vintages, fx=fx_info,
                )
            )
        return out

    # Record monetary facts in a currency we were not given a rate for.
    for (taxonomy, tag, unit, fy) in selected:
        if unit != target_currency and len(unit) == 3 and unit.isupper() and unit not in fx_rates:
            exclusions.append(
                {"tag": f"{taxonomy}:{tag}", "unit": unit, "fiscal_year": fy,
                 "reason": f"reported in {unit}; no explicit FX rate (with date and source) was passed"}
            )

    fiscal_years = sorted({k[3] for k in selected})
    values: dict[tuple[str, int], ConceptValue] = {}
    for concept in concepts.values():
        if concept.requires_report_extraction:
            continue
        for fy in fiscal_years:
            chosen_value: ConceptValue | None = None
            alternatives: list[str] = []
            for cand in concept.candidates:
                picked = _select(cand, concept, fy)
                if picked is None:
                    continue
                if chosen_value is None:
                    chosen_value = ConceptValue(
                        concept=concept.concept_id, fiscal_year=fy,
                        value=sum(p.normalized_value for p in picked),
                        candidate=cand.label, note=cand.note, facts=tuple(picked),
                    )
                else:
                    alternatives.append(cand.label)
            if chosen_value is not None:
                values[(concept.concept_id, fy)] = replace(
                    chosen_value, alternatives=tuple(alternatives)
                )

    selected_facts = {}
    for (taxonomy, tag, unit, fy), (f, vintages) in selected.items():
        selected_facts[(tag, unit, fy)] = SelectedFact(
            taxonomy=taxonomy, tag=tag, unit=unit, value=f.value, normalized_value=float(f.value),
            period_type=f.period_type, start=f.start, end=f.end, fiscal_year=fy, accn=f.accn,
            form=f.form, filed=f.filed, fy=f.fy, fp=f.fp, frame=f.frame, vintages=vintages,
        )

    known = {"company_id", "name", "issuer_name", "synthetic", "fiscal_year_end", "currency",
             "review_status", "extraction_status", "source"}
    return NormalizedCompany(
        company_id=str(company["company_id"]),
        name=str(company.get("name") or company.get("issuer_name") or company["company_id"]),
        synthetic=synthetic,
        fiscal_year_end=fye,
        currency=target_currency,
        review_status=str(company.get("review_status") or ("synthetic_fixture" if synthetic else "not_reviewed")),
        extraction_status=str(company.get("extraction_status") or ("generated_synthetic" if synthetic
                                                                      else "extracted_xbrl")),
        source=dict(company.get("source") or {}),
        values=values,
        fiscal_years=fiscal_years,
        exclusions=exclusions,
        metadata={k: v for k, v in company.items() if k not in known},
        selected=selected_facts,
    )


def normalize_fixture(doc: Mapping[str, Any], **kwargs: Any) -> NormalizedCompany:
    """Normalise one company document of a fixture file (real or synthetic)."""
    synthetic = bool(doc.get("synthetic", doc.get("company", {}).get("synthetic", False)))
    company = {
        **doc.get("company", {}),
        "synthetic": synthetic,
        "review_status": doc.get("review_status", doc.get("company", {}).get("review_status")),
        "extraction_status": doc.get("extraction_status", doc.get("company", {}).get("extraction_status")),
        "source": doc.get("source") or {},
    }
    return normalize_company(doc.get("facts", []), company=company, **kwargs)
