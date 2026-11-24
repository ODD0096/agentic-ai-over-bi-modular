# Frontier Finance — Predictive Intelligence Admin v3

## UX outline (English)

**Design goal:** keep all underlying Predictive Intelligence capabilities; simplify what a finance admin has to decide. The HTML is a static, offline React demonstration with synthetic metrics and fictional internal database/table names. External provider links point to official portals; series metadata is not live fetched or verified in the HTML.

## Information architecture

| Screen | Main user decision | Key UI | Existing / proposed |
|---|---|---|---|
| Overview | Which thresholds govern future models? | Direct editable six-threshold policy, hero and decision cards | Overview metrics exist; direct policy editor, train/validation and top-one/top-two concentration thresholds are proposed |
| 01 Ontology Scan | Which prediction opportunity should I build? | Scan button, eligibility cards, available history, AutoGluon pre-test protocol | Scan and fast pre-test exist; AutoGluon pre-test is proposed/not installed |
| 02 Configure | What is predicted, for whom and why? | Business Owner required, business unit, purpose, horizon, policy, driver selection | Core owner/form and thresholds exist; new policy enhancements proposed |
| 03 Test & Drivers | Is this credible and what does it actually use? | Forecast, WAPE/bias, risk cards, waterfall, timelines, relationships, provenance, comparison | Existing core; overfit, concentration and lineage panel additions proposed |
| 04 External Driver Discovery | Could public data improve the model? | Curated provider search, official links, license notes, candidate review | New subview of screen 03; real connector/web search to implement |
| 04 Approvals | Who must make the next decision? | Role-aware queue, owner sign-off, model passport, formal audit | Core governance exists; simplified UI proposed |
| 05 Publish & Place | Which exact widget or dashboard row shows the forecast? | Library vs module dashboard, slot, widget type, governed preview | Coarse widget placements exist; specific module/dashboard row targeting proposed |
| Live & Monitor | Are forecasts safe, current and owned? | Drift, freshness, bias, review tasks, expiry, audit | Core exists; additional risk/owner alerts proposed |
| Model Lab | Does a specialist need to diagnose a model? | MLflow, runs, datasets, technical criteria, source provenance | Existing technical screens; keep them accessible |

## Threshold semantics

- **Recommended history:** months of history for screening; existing 24 / absolute 10.
- **Relative improvement:** `(baseline rolling WAPE - candidate rolling WAPE)/baseline rolling WAPE` with existing default of 2%.
- **Absolute forecast bias:** measured out-of-sample systematic over/under forecast, default 8% absolute.
- **Overfitting gap:** `(rolling WAPE - in-sample WAPE)` in percentage points, proposed 3 pp review threshold.
- **Top-one / top-two model dependence:** share of absolute grouped feature contributions explained by the leading one/two predictive feature families, proposed default 55% / 80%. Not causal, not comparable for unsupported/univariate engines; require ablation and correlation review.
- **Origin stability:** standard deviation of rolling-origin WAPE in percentage points, proposed 4 pp threshold.
- **Drift PSI:** existing alert 0.25, warning 0.10.
- **Data freshness:** existing 45 days.

## Internal driver discovery

Every visible driver needs an ontology-backed identity, permission-scoped source, a real connector/database/schema/table/column, unit and correct availability timestamp. Data source names shown in the HTML are **explicitly fictional** examples. Driver choice is subject to quality gates and incremental model comparison.

## External driver discovery

Real online provider portals researched for the concept: EIA, World Bank Pink Sheet, ECB Data Portal and NASA POWER. The offline HTML shows a curated searchable list with official URLs and opens web searches in a separate browser tab. **It does not search live provider APIs.** Production work includes provider connector/search implementation, actual series metadata and licenses, legal/data-owner review, as-of data alignment and incrementally improved rolling backtests.

## Vertical Quick Help

Eight steps, corresponding to the actual engine pipeline: `Discover → Prepare → Train → Validate → Approve → Deploy → Forecast → Monitor`. Highlight the active stage and let users click back to a relevant main screen. Context-specific guidance remains below the journey.

## Code-reuse principle

Do not reimplement the predictive engine or create a shadow widget registry. Extend existing `discover`, `dataset`, `engines`, `pipeline`, `governance`, `forecasts`, `insights`, `WidgetStudio`, `ForecastWidget`, and FP&A ForecastTab. Separate approved-model readiness, official-run success, warehouse publication, dashboard placement and final business-outlook approval.
