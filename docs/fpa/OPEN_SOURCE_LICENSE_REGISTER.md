# Open-source and data licence register — Budgeting & FP&A (spec v2.0 §N)

Rule followed (spec N1/N2): reuse what the repository already pins; add a dependency only with a pin, its licence,
notice, transitive check, compatibility and data-rights check. **This build added no new dependency** (Python or
JavaScript). Licences below are read from the installed packages' metadata in the `auto-ontology:latest` image and
`frontend/node_modules` on 12 Nov 2026 — project labels, **not a completed legal audit** (spec N1 footnote).

## 1. Code the FP&A module uses (all already in the repository)

| Package | Pinned version | Licence (package metadata) | Used for | Status |
|---|---|---|---|---|
| numpy | 2.5.2 | BSD-3-Clause AND 0BSD AND MIT AND Zlib … | engine arithmetic, Monte Carlo (PCG64) | REUSE EXISTING |
| scipy | 1.18.1 | BSD (classifier), bundled HiGHS (MIT) | `optimize` (HiGHS LP) for the cash-floor optimiser | REUSE EXISTING (spec: "reuse if available" — it was) |
| httpx | 0.28.1 | BSD-3-Clause | SEC EDGAR adapter | REUSE EXISTING |
| psycopg | 3.3.4 | LGPL-3.0-only | PostgreSQL access (already the platform's driver; dynamically linked) | REUSE EXISTING |
| pydantic | 2.13.5 | MIT | typed FP&A settings, API bodies, the review agent's structured answer | REUSE EXISTING |
| fastapi | 0.141.1 | MIT | `/api/fpa` routes | REUSE EXISTING |
| PyYAML | 6.0.3 | MIT | module manifest and templates | REUSE EXISTING |
| openai (SDK) | 2.44.0 | Apache-2.0 | the module agents' provider (to the local Claude CLI proxy) | REUSE EXISTING |
| anthropic (SDK) | 2.6.0 | Apache-2.0 | alternative provider, unchanged | REUSE EXISTING |
| statsforecast | 2.1.1 | Apache-2.0 | existing Predictive Intelligence runs the Forecast tab binds to (not re-run) | REUSE EXISTING |
| statsmodels | 0.15.0 | BSD-3-Clause | existing predict code; not used new | REUSE EXISTING |
| shap | 0.54.1 | MIT | existing run explanations shown in the Forecast widget's Drivers tab | REUSE EXISTING |
| mlflow-skinny | 3.18.0 | Apache-2.0 | existing tracking; not used new | REUSE EXISTING |
| duckdb | 1.5.5 | MIT | not used by this module | REUSE EXISTING (unused) |
| langgraph | 1.2.11 | MIT | not used: the Work runtime is the workflow engine | REUSE EXISTING (unused) |
| next / react | 16.3.8 / 19.2.4 | MIT / MIT | screens | REUSE EXISTING |
| @xyflow/react, @dnd-kit/core, @rjsf/core | 12.8.2, 6.3.1, 5.24.12 | MIT, MIT, Apache-2.0 | Work screens the workspaces reuse | REUSE EXISTING (added with the Work platform, 11 Nov) |

Charts are the repository's own SVG components (`frontend/components/packs/charts.tsx`); Apache ECharts was not added.

## 2. Candidates of spec N1 — not added

| Package | Spec decision | Here | Why |
|---|---|---|---|
| HierarchicalForecast | P1 spike | not added | no hierarchy gap shown yet |
| SALib | P1 candidate | not added | one-way/two-way/stress sensitivity built on the engine; Sobol/Morris not needed yet |
| OR-Tools | P2 optional | not added | the cash-floor problem is an LP; scipy HiGHS suffices |
| PyMC | not default | not added | — |
| EdgarTools | P1 preferred for SEC | not added | SEC companyfacts JSON read directly with httpx; no extra dependency needed |
| Arelle | P1 preferred for ESEF | not added | ESEF extraction not built (PROPOSED) |
| Docling | P1 after model-licence check | not added | PDF extraction not built; model weights would need their own licence review |
| pypdf | optional | not added | — |
| Apache ECharts | optional | not added | existing SVG charts reused |
| OpenBB ODP | research only | not added | — |

## 3. Data sources and their terms

| Source | What is stored | Terms / policy applied |
|---|---|---|
| US SEC EDGAR XBRL `companyfacts` (9 issuers: GXO, CHRW, EXPD, R, HUBG, COP, EOG, DVN, OXY; APA dropped — no standard revenue tag) | only the facts the KPI catalogue needs, with issuer, CIK, accession number, form, filed date, tag, period, unit, and the sha256 of the full response (`modules/budgeting_fpa/peers/fixtures/sec_real/`) | public information disseminated by the SEC; fair access followed: identifying, non-personal User-Agent (`SEC_EDGAR_USER_AGENT`), ≤ 5 requests/s (SEC limit 10/s), cached, no crawling; 11 requests in total. Export policy in the app: link to the official filing only, no redistribution of documents. Facts are `not_reviewed` until a person confirms them. |
| Synthetic peers | 10 fictional companies (`synthetic_peers.json`), labelled SYNTHETIC everywhere | generated from a seed; never pooled with real filings (code refuses it); never reviewed into an official benchmark |
| Demo warehouses (Cedarline, Qarnet) | generated from the mock-up seeds of the design repository (`mockup/api/mockup_api/seed*.py`, `og_data.py`), all fictional | labelled synthetic in the data, the tenants and the screens; market series (Brent, CPI, Euribor, EUR/USD) are synthetic, not real market data |
| Model provider | prompts and evidence summaries sent to the configured model (local Claude CLI proxy) | agents read/verify/propose only; HR detail never in a prompt (`fpa_hr_privacy` control); no secret in prompts |

A software licence gives no rights over the data a tool parses (spec K6); none is assumed.

## 4. Notice and SBOM

No new third-party code is vendored, so no new NOTICE entries are needed. The existing lock files
(`requirements.txt`, `frontend/pnpm-lock.yaml`) are the bill of materials; an SBOM export (e.g. CycloneDX) is **not
generated in this build** (PROPOSED).

## 3. Decision Optimization Engine (spec 02 §15, 13 Nov 2026)

**No new dependency.** The optimizer stays on the pinned scipy (`linprog(method="highs")`, HiGHS as bundled by scipy)
and numpy; OR-Tools, Pyomo, CVXPY, PuLP and a direct `highspy` were not added (P1/P2 candidates only, spec §15.1).

| Item | Evidence (read 13 Nov 2026 from the worktree's venv, macOS arm64, Python 3.12.9) | Status |
|---|---|---|
| scipy | 1.18.1 (`uv.lock`; `scipy-1.18.1.dist-info`), licence field "Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers" (BSD-3-Clause text) | REUSE EXISTING, pinned |
| HiGHS (inside scipy) | the arm64 wheel's `dist-info/LICENSE.txt` carries **no separate HiGHS notice**; upstream HiGHS core is MIT (spec §15). The bundled build variant and its NOTICE are **not verified** from the installed artifact | OPEN — verify the release image's wheel (bundled-licence file) before release (spec OPT-067) |
| numpy | 2.5.2 | REUSE EXISTING |
| Solver build recorded per run | `fpa_opt_run.solver_build` = scipy, numpy, "HiGHS bundled with scipy", python, platform | DONE (OPT-R14) |

SBOM, vulnerability scan and transitive licence review of the release image are not part of this build (OPT-067:
DEFERRED to release evidence O9).
