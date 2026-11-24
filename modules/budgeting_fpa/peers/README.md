# Peer benchmarking — data and calculation (`modules/budgeting_fpa/peers`)

The back end of Dashboard 04 *Peer Benchmarking* (spec D5, K1–K6, M5; ADR-FPA-008, ADR-FPA-012).
Pure Python on `httpx` and the standard library; no other dependency. The store tables
(`fpa_peer_*`), the API and the screens live elsewhere and consume this package.

| File | What it does |
|---|---|
| `sec.py` | SEC EDGAR adapter: `company_tickers.json` and XBRL `companyfacts`; User-Agent, 5 req/s process-wide limiter, retries, disk cache; raw facts exactly as reported |
| `catalog.py` | The KPI catalogue as data: 10 core KPIs (K3, `metric-v1`), canonical concepts with ordered us-gaap tags, sector catalogues (K4) |
| `normalize.py` | Annual 10-K facts per fiscal year, filing vintages, sign, currency |
| `compute.py` | KPIs per company-year (N/A with reason, never 0), peer statistics, comparability exclusions, own vs peers |
| `synthetic.py` | The separate, labelled synthetic peer set |
| `anonymise.py` | Real peers under a letter (`Peer A` …): what the store and the screens get instead of name, ticker, CIK and URL |
| `build_fixtures.py` | Fetches the real baskets once and writes the fixtures |
| `fixtures/` | `sec_real/` (real, one file per company + `manifest.json`) and `synthetic_peers.json` |

## Real and synthetic are two separate sets

| | Real (`fixtures/sec_real/`) | Synthetic (`fixtures/synthetic_peers.json`) |
|---|---|---|
| What | SEC EDGAR XBRL facts of US-listed issuers | Fictional companies, names ending in "(synthetic)" |
| Row flags | `synthetic: false`, `review_status: "not_reviewed"`, `extraction_status: "extracted_xbrl"` | `synthetic: true`, `review_status: "synthetic_fixture"`, `extraction_status: "generated_synthetic"` |
| Provenance | CIK and issuer name as SEC returns them, companyfacts URL, `fetched_at`, sha256 of the full response; per fact: tag, accn, form, filed, period | seed `20261112`, fixture version `peer-synthetic-1`; no CIK, no accn, no URL |
| Use | Live demo after a person reviews the facts in the app | UI fixtures and tests |

They are never mixed: `normalize` refuses a synthetic row in a real company, and every
pooling function (`build_pool`, `benchmark`, `own_vs_peers`) raises `MixedPeerSetError` on
a mix. No figure is ever put on a real company's name that is not in its SEC data: a value
that is not reported is absent (`None` with the reason).

Real facts are **extracted, not reviewed**. `benchmark(..., require_reviewed=True)` admits
only rows a person has marked `reviewed`/`approved`; the default is an explicitly labelled
"unreviewed preview".

## Real peers are shown under a letter

Owner decision, 12 Nov 2026: no real company is named in the product. The store and every response carry
`Peer A`, `Peer B` … (per basket, in `manifest.json` order) instead of the issuer name; the ticker, CIK and
companyfacts URL are withheld and review notes are scrubbed of names (`anonymise.py`, applied in
`auto_ontology/server/fpa/peers.py` on seeding and on every read, so a store seeded before the letters shows them
too; seeding again writes them into the store). The filing accession numbers and XBRL tags stay on each fact, so
every figure still traces to its filing. **This table is the key**; it and the fixtures are the only places that
name the companies.

## The real baskets (fetched 2026-11-11 21:21 UTC)

Each ticker was looked up in SEC's `company_tickers.json`; the CIK used is SEC's (all ten
matched the expected CIK). Fiscal years kept: 2021–2025 plus fiscal 2020 as the base year for
growth and opening balances. All year ends are 31 December.

| Basket (for) | Shown as | Ticker | Issuer (as SEC returns it) | CIK | Fiscal years |
|---|---|---|---|---|---|
| distribution_logistics (Cedarline Group) | Peer A | GXO | GXO Logistics, Inc. | 0001852244 | 2021–2025 |
| | Peer B | CHRW | C.H. ROBINSON WORLDWIDE, INC. | 0001043277 | 2021–2025 |
| | Peer C | EXPD | EXPEDITORS INTERNATIONAL OF WASHINGTON, INC. | 0000746515 | 2021–2025 |
| | Peer D | R | RYDER SYSTEM INC | 0000085961 | 2021–2025 |
| | Peer E | HUBG | HUB GROUP, INC. | 0000940942 | 2021–2024 (no FY2025 10-K in companyfacts at fetch time) |
| oil_gas_upstream (Qarnet Energy Group) | Peer A | COP | ConocoPhillips | 0001163165 | 2021–2025 |
| | Peer B | EOG | EOG RESOURCES, INC. | 0000821189 | 2021–2025 |
| | Peer C | DVN | DEVON ENERGY CORP/DE | 0001090012 | 2021–2025 |
| | Peer D | OXY | OCCIDENTAL PETROLEUM CORPORATION | 0000797468 | 2021–2025 |

**Dropped:** APA (APA CORPORATION, CIK 0001841666) — companyfacts holds no total-revenue fact
under a standard us-gaap tag in its 10-Ks (companyfacts carries only non-dimensional
standard-taxonomy facts), so no KPI could use it.

What the real data does and does not support (this is the honest state, not a defect to fill):

* COP, DVN, OXY and Ryder report no `OperatingIncomeLoss` fact, so every KPI built on
  operating income or computed EBITDA is N/A for them. In the upstream basket only EOG has
  these KPIs: they return `insufficient_peers` (no percentiles).
* No logistics issuer reports a COGS fact except Hub Group for 2020–2022 (DPO 2021–2022 only);
  DIO is N/A for the whole logistics basket. Upstream DPO/DIO exist only for COP and OXY.
* Expeditors reports no borrowings tag: Net debt/EBITDA is N/A (a missing tag is not read as zero).
* ConocoPhillips: receivables are not under a standard tag (DSO N/A) and capex only for
  2021–2022 (`PaymentsToAcquireProductiveAssets`); later years are N/A.
* Occidental's `CostOfGoodsAndServicesSold` covers only part of its cost base: DPO 416–453 days
  (flagged above 365 days) and DIO 218–246 days. OXY also has chemical and midstream segments
  and Ryder is asset-heavy; both carry `review_notes` for the reviewer's eligibility decision (K4).
* Real 10-K/A vintages are present (e.g. Devon's 10-K/A of 2026-04-21 amends net income).

## Rules

* **Facts** are kept exactly as reported (taxonomy, concept, unit, value, start/end or instant,
  fy, fp, form, filed, accn, frame). Only 10-K and 10-K/A; durations of 350–380 days and
  instants on the fiscal year end. The fiscal year comes from the period end (a period
  ending 1–7 January belongs to the year before), never from the filing's `fy` field.
* **Tags.** Each canonical concept tries its us-gaap tags in catalogue order per fiscal year;
  the tag used, the alternatives that also had a value, and any definition note (e.g. "includes
  restricted cash") travel with every KPI. A tag change between years is flagged.
* **Vintages.** Every filing reporting the same tag/unit/period is a vintage; the latest filed
  is used (a 10-K/A wins a same-day tie) and the older ones are kept unchanged with
  `value_changed`. A restated or amended input is flagged on the KPI.
* **Signs and currency.** Capex payments are positive outflows as reported. XBRL values are in
  units (no scale). Only USD is used; another currency needs an explicit `FxRate(currency,
  rate, rate_date, source)`, otherwise the fact is excluded with the reason.
* **KPIs** (`metric-v1`): revenue growth, operating margin, EBITDA margin, ROCE, capex
  intensity, CFO conversion, net debt/EBITDA, DSO, DPO, DIO. EBITDA is "computed EBITDA
  (operating income + D&A), not company-reported adjusted EBITDA" (non-GAAP). Balances are
  averaged as (opening + closing) / 2. A missing input, a zero denominator, or a negative
  denominator where the ratio is not meaningful gives `None` with the reason. DSO uses total
  revenue as the credit-sales base and DPO uses COGS — both stated in the definition.
* **Peer statistics:** median, P25, P75 (linear interpolation, Hyndman–Fan type 7 =
  numpy "linear" = Excel PERCENTILE.INC), min, max, n — only when at least `min_valid_peers`
  (default 3, as `FPAModuleSettings.peer_benchmarking.min_valid_peers_for_percentile`) valid,
  comparable values exist; otherwise `insufficient_peers` with n and nothing else (PEER-04).
* **Comparability:** an EBITDA definition that differs from the basis, a fiscal year end more
  than 92 days (≈3 months) away, or a reviewer's `noncomparable_reasons` exclude a value from
  the pool with the reason (PEER-03). `own_vs_peers` takes the own value as an argument and
  returns the delta to the median and "Rank r of n+1 based on n compatible peers".

## Sources and terms

* **SEC EDGAR** (`data.sec.gov` companyfacts, `www.sec.gov/files/company_tickers.json`): public
  information disseminated by the SEC; the figures are reported by the issuers. SEC fair access
  allows at most 10 requests/second per user across machines and requires an identifying
  User-Agent; this package stays at 5/s process-wide, retries 429/5xx at most 3 times with
  backoff (honouring `Retry-After`), caches on disk and never crawls. Nothing is fetched on
  import or page load.
* **User-Agent:** `SEC_EDGAR_USER_AGENT`, default
  `FrontierFinance-PeerBenchmark/0.1 (local demo; peer-benchmarking@frontier-finance.example)`.
  An address at a personal mailbox provider is refused; use an organisational contact.
  A custom value is not written into the fixtures.
* Only the facts the catalogue needs are stored, not the full responses.
* A software licence (MIT, Apache, …) of any parser gives no rights over the data it parses.

## Rebuild the fixtures

```sh
cd ~/tools/auto-ontology
# real (11 requests: ticker map + 10 companyfacts, at most 5/s) and synthetic
docker run --rm -u root -v "$PWD":/app -w /app --entrypoint /opt/venv/bin/python auto-ontology:latest \
  -m modules.budgeting_fpa.peers.build_fixtures --out modules/budgeting_fpa/peers/fixtures \
  [--cache-dir /some/cache]          # optional: full responses cached; a rebuild then sends no request
# synthetic only (offline)
... -m modules.budgeting_fpa.peers.build_fixtures --out modules/budgeting_fpa/peers/fixtures --skip-real
```

The manifest records the requests sent in that run and how many responses came from the cache;
each source keeps the `fetched_at` of the moment SEC served it.

## Tests

```sh
docker run --rm -u root -v "$PWD":/app -w /app --entrypoint sh auto-ontology:latest -c \
  "/opt/venv/bin/python -m ensurepip >/dev/null 2>&1; /opt/venv/bin/python -m pip -q install pytest pytest-timeout >/dev/null 2>&1; \
   /opt/venv/bin/python -m pytest -q -p no:cacheprovider --timeout=300 modules/budgeting_fpa/peers/tests"
```

Offline: the tests read the fixtures and mock `httpx`. They cover catalogue completeness,
N/A-not-0, PEER-01 (every real KPI carries accn + tag + period), PEER-03, PEER-04, PEER-05
(an amendment is a new vintage, the old one is kept), the 5/s limiter on a fake clock, the
User-Agent, retries, the cache, and that real and synthetic never pool.

## Not built here

* **Annual-report extraction** (PDF via Docling, ESEF/inline XBRL via Arelle, UK Companies
  House): not built. EdgarTools and Arelle are spec candidates (N1) and are **not installed**.
  Sector KPIs that need report disclosures (production boe/d, realised prices, lifting and
  production cost per boe, reserves, revenue per FTE, logistics expense %, OTIF, store KPIs)
  are catalogued as `requires_report_extraction` and are never computed or filled in.
* **MENA / Gulf peers:** there is no uniform public Gulf/MENA filings API. Such peers need
  official investor-relations, regulator or exchange reports, or client uploads with explicit
  permission to use, plus extraction and human review.
* **PEER-02 and PEER-06** (PDF-parsed facts; export rights of original documents) belong to the
  extraction and export layers, not to this package.
* The review workflow, `fpa_peer_*` store tables, API and screens are built elsewhere.
