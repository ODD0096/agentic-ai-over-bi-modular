"""The peer KPI catalogue, as data (spec K3, K4; ADR-FPA-008).

* :data:`CANONICAL_CONCEPTS` — the canonical concepts the formulas use, each with an
  ordered list of us-gaap tags to try. The tag actually used is recorded per fact.
* :data:`CORE_KPIS` — the ten core financial KPIs of spec K3, definition version
  ``metric-v1``: formula in canonical concepts, unit, comparability controls (K3),
  non-GAAP marking.
* :data:`SECTOR_CATALOGUES` — sector KPI metadata (K4). A KPI that needs a
  disclosure outside XBRL is ``requires_report_extraction``; it is not computed and
  never filled with a plausible value.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

METRIC_DEFINITION_VERSION = "metric-v1"

EBITDA_DEFINITION_COMPUTED = "computed_operating_income_plus_da"
EBITDA_LABEL = "computed EBITDA (operating income + D&A), not company-reported adjusted EBITDA"

DAYS_IN_YEAR = 365

# Period bases a formula term can read.
PERIOD = "period"  # the fiscal-year duration value of year t
PRIOR_PERIOD = "prior_period"  # the fiscal-year duration value of year t-1
CLOSING = "closing"  # the balance at the fiscal year end of year t
AVERAGE = "average"  # (balance at end of t-1 + balance at end of t) / 2
BASES = (PERIOD, PRIOR_PERIOD, CLOSING, AVERAGE)


@dataclass(frozen=True)
class TagCandidate:
    """One way to read a canonical concept: a single tag, or several tags summed.

    All tags of a summed candidate must be reported for the same period. ``sign``
    converts the reported sign to the canonical sign; ``note`` is a definition
    difference the reviewer must see (it travels with every KPI that uses it).
    """

    tags: tuple[str, ...]
    taxonomy: str = "us-gaap"
    sign: int = 1
    note: str | None = None
    signs: tuple[int, ...] | None = None  # per tag, for "gross less allowance"

    @property
    def tag_signs(self) -> tuple[int, ...]:
        return self.signs if self.signs is not None else (1,) * len(self.tags)

    @property
    def label(self) -> str:
        parts = []
        for i, (tag, s) in enumerate(zip(self.tags, self.tag_signs)):
            op = ("- " if s < 0 else "") if i == 0 else (" - " if s < 0 else " + ")
            parts.append(f"{op}{self.taxonomy}:{tag}")
        return "".join(parts)


def _c(*tags: str, note: str | None = None, sign: int = 1,
       signs: tuple[int, ...] | None = None) -> TagCandidate:
    if signs is not None and len(signs) != len(tags):
        raise ValueError("one sign per tag")
    return TagCandidate(tags=tuple(tags), note=note, sign=sign, signs=signs)


@dataclass(frozen=True)
class CanonicalConcept:
    concept_id: str
    name: str
    period_type: str  # "duration" | "instant"
    unit: str  # "USD" for monetary concepts
    sign_convention: str
    candidates: tuple[TagCandidate, ...]
    requires_report_extraction: bool = False
    description: str = ""

    @property
    def monetary(self) -> bool:
        return self.unit == "USD"


CANONICAL_CONCEPTS: dict[str, CanonicalConcept] = {
    c.concept_id: c
    for c in (
        CanonicalConcept(
            "revenue", "Revenue", "duration", "USD", "positive",
            (
                _c("Revenues"),
                _c("RevenueFromContractWithCustomerExcludingAssessedTax"),
                _c("RevenueFromContractWithCustomerIncludingAssessedTax"),
                _c("SalesRevenueNet"),
                _c("SalesRevenueServicesNet"),
                _c("SalesRevenueGoodsNet"),
            ),
            description="Total revenue as the company tags it; the tag used is recorded per fact.",
        ),
        CanonicalConcept(
            "operating_income", "Operating income (EBIT in metric-v1)", "duration", "USD",
            "income positive, loss negative",
            (_c("OperatingIncomeLoss"),),
            description=(
                "The reported operating income subtotal. Many upstream issuers present no "
                "operating income line; then the concept is absent and every KPI using it is N/A."
            ),
        ),
        CanonicalConcept(
            "depreciation_amortization", "Depreciation, depletion and amortisation", "duration",
            "USD", "positive expense",
            (
                _c("DepreciationDepletionAndAmortization"),
                _c("DepreciationAndAmortization"),
                _c("DepreciationAmortizationAndAccretionNet",
                   note="includes accretion of asset retirement obligations"),
                _c("Depreciation", note="depreciation only; amortisation not included"),
            ),
        ),
        CanonicalConcept(
            "capex", "Capital expenditure (cash)", "duration", "USD",
            "positive outflow (payments are reported positive in PaymentsToAcquire* tags)",
            (
                _c("PaymentsToAcquirePropertyPlantAndEquipment"),
                _c("PaymentsToAcquireProductiveAssets"),
                _c("PaymentsToAcquireOilAndGasPropertyAndEquipment"),
                _c("PaymentsToAcquireOilAndGasProperty"),
            ),
            description="Cash paid for property, plant and equipment (cash basis, not additions).",
        ),
        CanonicalConcept(
            "operating_cash_flow", "Operating cash flow", "duration", "USD",
            "inflow positive, outflow negative",
            (
                _c("NetCashProvidedByUsedInOperatingActivities"),
                _c("NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
                   note="continuing operations only"),
            ),
        ),
        CanonicalConcept(
            "total_debt", "Total borrowings", "instant", "USD", "positive liability",
            (
                _c("LongTermDebt", note="long-term debt including current maturities; "
                                        "short-term borrowings not included"),
                _c("DebtLongtermAndShorttermCombinedAmount"),
                _c("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
                   note="includes finance lease obligations"),
                _c("DebtAndCapitalLeaseObligations", note="includes finance lease obligations"),
                _c("LongTermDebtNoncurrent", "LongTermDebtCurrent",
                   note="sum of non-current and current long-term debt"),
                _c("LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent",
                   note="sum of non-current and current debt including finance leases"),
                _c("LongTermDebtNoncurrent",
                   note="non-current long-term debt only; current maturities not reported"),
                _c("LongTermDebtAndCapitalLeaseObligations",
                   note="non-current debt incl. finance leases only; current maturities not reported"),
            ),
            description="Borrowings; operating lease liabilities are excluded in metric-v1.",
        ),
        CanonicalConcept(
            "cash", "Cash and cash equivalents", "instant", "USD", "positive asset",
            (
                _c("CashAndCashEquivalentsAtCarryingValue"),
                _c("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
                   note="includes restricted cash"),
                _c("Cash", note="cash only"),
            ),
        ),
        CanonicalConcept(
            "receivables", "Trade receivables", "instant", "USD", "positive asset",
            (
                _c("AccountsReceivableNetCurrent"),
                _c("ReceivablesNetCurrent", note="all current receivables, not trade only"),
                _c("AccountsNotesAndLoansReceivableNetCurrent", note="includes notes and loans"),
                _c("AccountsReceivableGrossCurrent", "AllowanceForDoubtfulAccountsReceivableCurrent",
                   signs=(1, -1), note="gross trade receivables less the allowance for doubtful accounts"),
            ),
        ),
        CanonicalConcept(
            "payables", "Trade payables", "instant", "USD", "positive liability",
            (
                _c("AccountsPayableCurrent"),
                _c("AccountsPayableTradeCurrent"),
                _c("AccountsPayableAndAccruedLiabilitiesCurrent", note="includes accrued liabilities"),
            ),
        ),
        CanonicalConcept(
            "inventory", "Inventory", "instant", "USD", "positive asset",
            (_c("InventoryNet"),),
        ),
        CanonicalConcept(
            "cogs", "Cost of goods and services sold", "duration", "USD", "positive expense",
            (
                _c("CostOfGoodsAndServicesSold"),
                _c("CostOfRevenue"),
                _c("CostOfGoodsSold"),
                _c("CostOfServices"),
            ),
        ),
        CanonicalConcept(
            "total_assets", "Total assets", "instant", "USD", "positive",
            (_c("Assets"),),
        ),
        CanonicalConcept(
            "current_liabilities", "Current liabilities", "instant", "USD", "positive",
            (_c("LiabilitiesCurrent"),),
        ),
        CanonicalConcept(
            "net_income", "Net income attributable to the parent", "duration", "USD",
            "income positive, loss negative",
            (
                _c("NetIncomeLoss"),
                _c("ProfitLoss", note="includes non-controlling interests"),
            ),
        ),
        CanonicalConcept(
            "production_boe_per_day", "Production (boe per day)", "duration", "boe/d", "positive",
            (),
            requires_report_extraction=True,
            description=(
                "Not a us-gaap XBRL element: production volumes sit in the annual report's "
                "operating/supplemental disclosures and need report extraction plus review."
            ),
        ),
    )
}


@dataclass(frozen=True)
class Term:
    concept: str
    basis: str
    sign: int = 1


@dataclass(frozen=True)
class MetricDefinition:
    metric_id: str
    name: str
    formula_text: str
    numerator: tuple[Term, ...]
    denominator: tuple[Term, ...]
    unit: str  # "ratio" | "multiple" | "days"
    comparability_controls: tuple[str, ...]
    favourable_direction: str  # "higher" | "lower" | "neutral"
    multiplier: float = 1.0
    offset: float = 0.0
    non_gaap: bool = False
    non_gaap_label: str | None = None
    uses_ebitda: bool = False
    definition_notes: tuple[str, ...] = ()
    definition_version: str = METRIC_DEFINITION_VERSION
    requires_positive_denominator: bool = True

    @property
    def concepts(self) -> set[str]:
        return {t.concept for t in self.numerator + self.denominator}


_EBITDA = (Term("operating_income", PERIOD), Term("depreciation_amortization", PERIOD))

CORE_KPIS: tuple[MetricDefinition, ...] = (
    MetricDefinition(
        "revenue_growth", "Revenue growth %",
        "revenue(t) / revenue(t-1) - 1",
        (Term("revenue", PERIOD),), (Term("revenue", PRIOR_PERIOD),),
        unit="ratio", offset=-1.0, favourable_direction="higher",
        comparability_controls=("scope", "discontinued operations", "FX", "fiscal-year comparability"),
    ),
    MetricDefinition(
        "operating_margin", "Operating margin",
        "operating_income(t) / revenue(t)",
        (Term("operating_income", PERIOD),), (Term("revenue", PERIOD),),
        unit="ratio", favourable_direction="higher",
        comparability_controls=("definition of operating profit", "exceptional costs"),
    ),
    MetricDefinition(
        "ebitda_margin", "EBITDA margin",
        "(operating_income(t) + depreciation_amortization(t)) / revenue(t)",
        _EBITDA, (Term("revenue", PERIOD),),
        unit="ratio", favourable_direction="higher",
        non_gaap=True, non_gaap_label=EBITDA_LABEL, uses_ebitda=True,
        comparability_controls=("EBITDA is often non-GAAP; reported and adjusted EBITDA kept separate",),
    ),
    MetricDefinition(
        "roce", "ROCE",
        "operating_income(t) / average(total_assets - current_liabilities)",
        (Term("operating_income", PERIOD),),
        (Term("total_assets", AVERAGE), Term("current_liabilities", AVERAGE, -1)),
        unit="ratio", favourable_direction="higher",
        comparability_controls=("consistent capital employed", "lease/debt policy"),
        definition_notes=(
            "EBIT is the reported operating income in metric-v1.",
            "Capital employed = total assets - current liabilities; average = (opening + closing) / 2.",
        ),
    ),
    MetricDefinition(
        "capex_intensity", "CapEx intensity",
        "capex(t) / revenue(t)",
        (Term("capex", PERIOD),), (Term("revenue", PERIOD),),
        unit="ratio", favourable_direction="neutral",
        comparability_controls=("cash vs additions/acquired assets",),
        definition_notes=("Capex is cash paid for PP&E (cash-flow statement), not additions.",),
    ),
    MetricDefinition(
        "cfo_conversion", "CFO conversion",
        "operating_cash_flow(t) / (operating_income(t) + depreciation_amortization(t))",
        (Term("operating_cash_flow", PERIOD),), _EBITDA,
        unit="ratio", favourable_direction="higher",
        non_gaap=True, non_gaap_label=EBITDA_LABEL, uses_ebitda=True,
        comparability_controls=("taxes", "working capital", "category definitions"),
    ),
    MetricDefinition(
        "net_debt_to_ebitda", "Net debt / EBITDA",
        "(total_debt(closing t) - cash(closing t)) / (operating_income(t) + depreciation_amortization(t))",
        (Term("total_debt", CLOSING), Term("cash", CLOSING, -1)), _EBITDA,
        unit="multiple", favourable_direction="lower",
        non_gaap=True, non_gaap_label=EBITDA_LABEL, uses_ebitda=True,
        comparability_controls=("leases/restricted cash", "sign", "zero denominator"),
        definition_notes=(
            "Operating lease liabilities excluded; EBITDA <= 0 gives N/A (not meaningful).",
        ),
    ),
    MetricDefinition(
        "dso", "DSO",
        "average(receivables) / revenue(t) x 365",
        (Term("receivables", AVERAGE),), (Term("revenue", PERIOD),),
        unit="days", multiplier=DAYS_IN_YEAR, favourable_direction="lower",
        comparability_controls=("credit sales data or N/A", "period"),
        definition_notes=(
            "Credit sales are not disclosed in XBRL; metric-v1 uses total revenue as the "
            "credit-sales base (all revenue assumed on credit).",
        ),
    ),
    MetricDefinition(
        "dpo", "DPO",
        "average(payables) / cogs(t) x 365",
        (Term("payables", AVERAGE),), (Term("cogs", PERIOD),),
        unit="days", multiplier=DAYS_IN_YEAR, favourable_direction="neutral",
        comparability_controls=("choose a policy (purchases or COGS) and apply it consistently",),
        definition_notes=("Policy in metric-v1: COGS as the base, applied to every company.",),
    ),
    MetricDefinition(
        "dio", "DIO",
        "average(inventory) / cogs(t) x 365",
        (Term("inventory", AVERAGE),), (Term("cogs", PERIOD),),
        unit="days", multiplier=DAYS_IN_YEAR, favourable_direction="lower",
        comparability_controls=("balance averages", "excluded inventory classes"),
    ),
)

CORE_KPI_IDS: tuple[str, ...] = tuple(m.metric_id for m in CORE_KPIS)
_METRICS = {m.metric_id: m for m in CORE_KPIS}


def get_metric(metric_id: str) -> MetricDefinition:
    try:
        return _METRICS[metric_id]
    except KeyError:
        raise KeyError(f"unknown metric {metric_id!r}") from None


def get_concept(concept_id: str) -> CanonicalConcept:
    try:
        return CANONICAL_CONCEPTS[concept_id]
    except KeyError:
        raise KeyError(f"unknown canonical concept {concept_id!r}") from None


def catalogue_tags(taxonomy: str = "us-gaap") -> set[str]:
    """Every tag any canonical concept may read (what a fixture must keep)."""
    return {
        tag
        for concept in CANONICAL_CONCEPTS.values()
        for cand in concept.candidates
        if cand.taxonomy == taxonomy
        for tag in cand.tags
    }


# ------------------------------------------------------------------- sectors

XBRL_COMPUTABLE = "xbrl_computable"
REQUIRES_REPORT_EXTRACTION = "requires_report_extraction"


@dataclass(frozen=True)
class SectorKpi:
    kpi_id: str
    name: str
    formula_text: str
    required_disclosures: tuple[str, ...]
    source: str  # XBRL_COMPUTABLE | REQUIRES_REPORT_EXTRACTION
    notes: str = ""


@dataclass(frozen=True)
class SectorCatalogue:
    sector_id: str
    name: str
    kpis: tuple[SectorKpi, ...]
    comparability_notes: tuple[str, ...] = field(default_factory=tuple)


_R = REQUIRES_REPORT_EXTRACTION
_X = XBRL_COMPUTABLE

SECTOR_CATALOGUES: dict[str, SectorCatalogue] = {
    s.sector_id: s
    for s in (
        SectorCatalogue(
            "oil_gas_upstream", "Oil & Gas - Upstream",
            (
                SectorKpi("production_boe_per_day", "Production (boe/d)",
                          "net production volume / days in period",
                          ("net production by product (oil, gas, NGL)", "boe conversion factor"), _R),
                SectorKpi("realized_price", "Realised price by product",
                          "product revenue / product volume (oil, gas, NGL separately)",
                          ("revenue by product", "volumes by product"), _R),
                SectorKpi("lifting_cost_per_boe", "Lifting cost per boe",
                          "lease operating expense / production (boe)",
                          ("lease operating expense", "production (boe)"), _R,
                          "Definitions differ (transport, production taxes); needs report extraction."),
                SectorKpi("production_cost_per_boe", "Production cost per boe",
                          "production costs / production (boe)",
                          ("production costs (supplemental O&G disclosure)", "production (boe)"), _R),
                SectorKpi("reserves_to_production", "Reserves-to-production (years)",
                          "proved reserves (boe) / annual production (boe)",
                          ("proved reserves (boe)", "annual production (boe)"), _R),
                SectorKpi("reserves_replacement", "Reserves replacement ratio",
                          "reserve additions (boe) / production (boe)",
                          ("reserves roll-forward", "production (boe)"), _R),
                SectorKpi("development_maintenance_capex", "Development / maintenance capex",
                          "capex split into development and maintenance",
                          ("capex by category",), _R),
                SectorKpi("reinvestment_ratio", "Reinvestment ratio",
                          "capex(t) / operating_cash_flow(t)",
                          ("capex (cash-flow statement)", "operating cash flow"), _X),
                SectorKpi("net_debt_to_cash_flow", "Debt and cash position",
                          "(total_debt - cash) at year end", ("borrowings", "cash"), _X),
            ),
            (
                "boe conversion (6:1 gas) and net entitlement vs working interest differ by issuer.",
                "No pooled percentiles across upstream and integrated/petrochemical segments that "
                "cannot be separated financially.",
                "Reserve classification, FX, transport and tax inclusions must be reviewed.",
            ),
        ),
        SectorCatalogue(
            "distribution_logistics", "Distribution / Logistics",
            (
                SectorKpi("gross_margin", "Gross margin", "(revenue(t) - cogs(t)) / revenue(t)",
                          ("revenue", "cost of goods and services sold"), _X,
                          "Many logistics issuers present no COGS subtotal; then N/A."),
                SectorKpi("revenue_per_fte", "Revenue per FTE", "revenue(t) / average FTE",
                          ("revenue", "employee count (FTE)"), _R,
                          "Headcount is a text disclosure, not a us-gaap fact."),
                SectorKpi("inventory_turnover", "Inventory turnover", "cogs(t) / average(inventory)",
                          ("cost of goods sold", "inventory"), _X),
                SectorKpi("dso_dpo_dio", "DSO / DPO / DIO", "see core KPIs dso, dpo, dio",
                          ("receivables", "payables", "inventory", "revenue", "cogs"), _X),
                SectorKpi("logistics_expense_pct", "Warehouse/logistics expense % of sales",
                          "warehouse and logistics expense / revenue",
                          ("warehouse and logistics expense",), _R),
                SectorKpi("transport_cost_per_unit", "Transport cost per delivered unit",
                          "transport cost / delivered units",
                          ("transport cost", "delivered units"), _R,
                          "Only where the company discloses delivered units."),
                SectorKpi("operating_cash_conversion", "Operating cash conversion",
                          "see core KPI cfo_conversion", ("operating cash flow", "operating income", "D&A"), _X),
                SectorKpi("otif", "OTIF / fulfilment", "company-defined", ("explicit metric definition",), _R,
                          "N/A unless the company defines the metric explicitly."),
            ),
            ("Asset-light brokers and asset-heavy carriers differ in capital intensity.",),
        ),
        SectorCatalogue(
            "retail", "Retail",
            (
                SectorKpi("comparable_store_growth", "Comparable store sales growth", "company-defined",
                          ("comparable store sales definition and figure",), _R),
                SectorKpi("gross_margin", "Gross margin", "(revenue(t) - cogs(t)) / revenue(t)",
                          ("revenue", "cost of goods sold"), _X),
                SectorKpi("inventory_turnover", "Inventory turnover", "cogs(t) / average(inventory)",
                          ("cost of goods sold", "inventory"), _X),
                SectorKpi("revenue_per_store", "Revenue per store", "revenue(t) / average store count",
                          ("store count",), _R),
                SectorKpi("revenue_per_sqm", "Revenue per m2", "revenue(t) / average selling area",
                          ("selling area",), _R, "Only if the area is disclosed consistently."),
            ),
        ),
    )
}


def catalogue_as_dict() -> dict[str, Any]:
    """The whole catalogue as plain data (for an API response or a review screen)."""
    return {
        "metric_definition_version": METRIC_DEFINITION_VERSION,
        "ebitda_definition": EBITDA_DEFINITION_COMPUTED,
        "ebitda_label": EBITDA_LABEL,
        "canonical_concepts": [
            {**asdict(c), "candidates": [{**asdict(t), "label": t.label} for t in c.candidates]}
            for c in CANONICAL_CONCEPTS.values()
        ],
        "core_kpis": [asdict(m) for m in CORE_KPIS],
        "sector_catalogues": [asdict(s) for s in SECTOR_CATALOGUES.values()],
    }
