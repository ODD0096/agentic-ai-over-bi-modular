# Frontier Finance — Implementatiebatch 01 / PR01

## Veiligheidsfix: W01 financiële gates gebruiken nooit een niet-gerelateerde working forecast

**Datum:** 13 november 2026  
**Repository:** `ayoubse/Agentic-AI-over-BI`  
**Branch:** `fix/w01-financial-gates-fail-closed-20261113`  
**Baseline:** `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`  
**Status:** code en unit-tests gecommit op feature branch; **niet gemerged, geen volledige CI/runtime-validatie**.

## Probleem

`auto_ontology/server/fpa/controls.py::_model_for` gebruikt `model.working_plan_id` als de Work-artifact niet `forecast_plan` of `workforce_plan` is. Voor W01 is de artifact echter `budget_plan`. Daardoor konden `fpa_bs_balances`, `fpa_cash_ties`, `fpa_no_closed_period_change` en andere enginecontroles voor W01 de working forecast controleren in plaats van de exacte budgetkandidaat. Zo kon een controle geldig lijken terwijl het budget zelf nog geen doorgerekende BS/CF heeft.

## Exacte fix

**File** `auto_ontology/server/fpa/controls.py`:

- Artifact `budget_plan` → `data.NeedsSetup` met expliciete foutmelding dat een version-bound budget-three-statement-run ontbreekt.
- Resultaat van `_engine_check` en `_cash_floor` → `Result(ok=False, unavailable=True)`. Een menselijke G3/G5-gate kan geen PASSED krijgen via een andere forecast.
- Artifact `forecast_plan` en `workforce_plan` → bestaande gepinde modelreferentie behouden.
- Andere (niet-budget) artifacttypen → bestaande fallback voorlopig behouden voor backward compatibility; later afzonderlijk per proces beoordelen.

**File** `modules/budgeting_fpa/tests/test_fpa_platform.py`:

- Nieuwe test `test_budget_three_statement_checks_fail_closed_without_candidate_run` voor BS, CF, closed-period-control en cashvloer.
- Nieuwe test `test_explicit_forecast_artifacts_still_use_their_pinned_plan` als regressie voor Forecast en Workforce.

## Wat is bewezen en wat niet?

| Activiteit | Resultaat |
|---|---|
| Repo baseline + relevante gate-registratie | Gecontroleerd via GitHub-connector |
| Codefix op branch | Gecommit |
| Nieuwe testcode op branch | Gecommit |
| Syntax-validatie van vervangende Python-functie | Lokaal PASS |
| pytest van volledige repo | **Niet uitgevoerd**; lokaal ontbreken o.a. `psycopg`, `sqlglot` en testdatabase |
| Integratietest van W01 G3/G5 | **Niet uitgevoerd** |
| Merge naar main / production deploy | **Niet uitgevoerd** |

## Vereiste vervolgstappen voordat gates weer kunnen slagen

1. Bouw `FinancialBudgetCalculationRun` voor exact `BudgetCandidate.hash`, `ApprovedTargetSetRef`, `BaselineRef`, fiscal calendar, engine/input/policy version.
2. Bewijs dat de finance-engine periodieke P&L/BS/CF afleidt van de budgetkandidaat zelf en dat resultaten bij die kandidaat passen; gebruik nooit forecasts als substituut.
3. Koppel G3/G5-controles en post-gate-manifests aan dezelfde run en versies; 409 bij stale wijziging.
4. Test positieve en negatieve voorbeelden, waaronder: wijzig budgetline na check, laat model-run van andere kandidaat zien, onvolledige FY2027-maanden, verkeerde entity/scope, ontbrekende cash bridge.
5. Voer CI, PostgreSQL-fixture-tests, tenantisolatie en SoD/security regressies uit. Merge uitsluitend na onafhankelijke review.

## Overige open P0-blokkades

Afzonderlijk aanpakken: G1 exact Target Package, G2 BU-level coverage en uitzonderingen, self-approval, named human accountability, scope- en SoD-handhaving, Drive DLP, legacy route cutover en succesvolle downstream publicatie.

Geen nieuwe post-Step-09 specificatie wordt hiervoor aangemaakt: dit document is een implementatie- en verificatiebewijs bij bestaande Specs 01–11.
