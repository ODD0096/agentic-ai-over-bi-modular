# FRONTIER FINANCE — BUDGETING & FP&A
## Definitieve geconsolideerde Claude-implementatiespecificatie

**Versie:** 2.0 · 12 november 2026  
**Doel:** complete functionele, UX-, data-, engine-, admin-, security- en implementatiespecificatie als één overdraagbaar document voor Claude Code.  
**Status:** **DESIGN / IMPLEMENTATION BRIEF**, géén claim dat de nieuwe FP&A-module al gebouwd of getest is.  
**Taal:** functionele specificatie Nederlands; behoud exacte zichtbare Engelse labels uit de referentie-UI waar aangegeven; code, API's en identificatoren Engelstalig.  
**Primaire codebasis:** `ayoubse/Agentic-AI-over-BI`, default `main`, bij review commit `2f74936e39e78c9ec7b1860d05b9f791ea28a4b8` (2026-11-08).  
**Ontwerp-/mockuprepo:** `ayoubse/Frontier-Finance`, default `main`, bij review commit `0471b4bfc4a9c9a1b9024d05893ac67717a6d091` (2026-11-05).  
**Voornaamste input:** gehele gesprek over Budgeting & FP&A, cockpit- en projectschermen, donkere Planning- en ECL-popupvoorbeelden, `Geplakte tekst(4).txt` en voorgaande `Frontier_Finance_Budgeting_FPA_Module_Integration_and_Peer_Benchmarking_Spec.md`.

> **Opdracht aan Claude:** Bouw een **integreerbare, tenant-configureerbare `budgeting_fpa`-module in de bestaande tool**. Geen tweede app, geen tweede agentframework, geen dubbele predictive engine, geen hardcoded mockups die doen alsof ze echt zijn. Ontwerp minimaal alle hieronder beschreven schermen, rollen, workspaces, pop-ups, wizard, datasets, berekeningen, servicecontracten, Admin-koppelingen, nieuwe Dashboard Overview en agent-postgate-review. Verander bestaande platforminterfaces uitsluitend via geteste, backward-compatible extensies. Leg elke aanname en implementeerstatus vast. Maak tijdens implementatie een traceerbare feature-/testmatrix; geen claims dat iets werkt zonder uitgevoerd bewijs.

---

# A. BESLUITEN UIT HET GESPREK (LEIDEND)

## A1. Niet-onderhandelbare productbeslissingen

| ID | Definitieve beslissing | Onderscheid met oude versies |
|---|---|---|
| D01 | **Eén module** `budgeting_fpa` binnen Frontier Finance, instelbaar per organisatie via bestaande Admin | Niet een op zichzelf draaiende FP&A-app |
| D02 | Globale navigatie behoudt **Home · Dashboards · Work · Projects · Agents · Personal · Settings**, aparte Admin-console | Geen nieuwe top-level app voor Scenarios of Peers |
| D03 | **Dashboards opent altijd eerst op `Dashboard Overview`**, met vier klikbare dashboardtiles en pijlbediening; tiles en arrows openen het onderliggende dashboard | Nieuwe eis; mag niet ontbreken |
| D04 | Vier dashboardbestemmingen: **Planning, Budget Control, Actuals & Variance, Peer Benchmarking** | Peers is volwaardig dashboard, niet alleen rapportje |
| D05 | Planning bevat exact vijf hoofdtabs: **Budget, Forecast, Scenarios, Workforce, Drivers** | `Driver Library` en `Driver Impact` samen in één **Drivers**-tab |
| D06 | Hergebruik bestaande **Forecast / Drivers / Model**-widget, ForecastChart, ForecastWidget, DriversTab en WidgetStudio, verbonden met run-ID's én Scenario Engine | Forecast-Drivers (modeluitleg) ≠ Planning-Drivers (bedrijfsaannames en impact) |
| D07 | Screenshots bepalen primaire visual language: lichte minimalistische Cockpit/Projects, compacte kaarten, subtiele labels, beperkte zichtbare complexiteit, consistente pop-ups; donkere Planning-screenshots leveren de functionaliteit | Geen dashboard-overload/AI-slop of alternatieve designsystemen |
| D08 | **Zeven workflowtemplates:** 6 vaste + Peer Benchmarking Review optioneel bij ingeschakelde peerfunctie | Niet alle workspaces hoeven vijf stappen te hebben |
| D09 | Iedere workspace heeft een **New Workspace Wizard** vóór aanmaak: type, scope/periode, inputs, taak- en eigenaarstoewijzing, planning/deadlines, review; AI mag voorstellen doen vanuit ontology/ownership | Geen direct lege workspace creëren |
| D10 | **Na iedere formele gate** controleert een agent onafhankelijk de ingediende, exacte versie en het menselijke besluit (**post-gate final review**) | Nieuw; geen alleen voorafgaande AI-samenvatting |
| D11 | **FP&A Head** is de financiële module-superapprover: kan alle zakelijke gate-besluiten accorderen, afwijzen, terugsturen, heropenen en overrulen binnen overeengekomen scoperechten, met reden/audit | Geen override van tenantautorisatie, integriteitschecks, wettelijke/gereguleerde of extern verplichte onafhankelijke sign-offs |
| D12 | Projectkaarten en workspace-detail gebruiken hetzelfde onderliggende procesobject; gedeelde Tasks/Work/Audit/evidence | Projects bevat geen kopie van budget- of modeldata |
| D13 | Cockpit behoudt **Prioritization, Your Projects, AI Insights/Business unit in focus, Insight Cards, Tasks**, donut/bar voor open afwijkingen en Analysis-popup | Alle screenshotfeatures behouden |
| D14 | Peer Benchmarking vergelijkt sector-KPI's uit **echte, herleidbare officiële jaarverslagen/XBRL**; exact bronbewijs en comparability, review en bronrechten zijn verplicht | Geen AI-verzonnen peers, ratio's of jaarcijfers |
| D15 | Hergebruik eerst aanwezige open-source dependencies en code; aanvullende repos alleen met gecontroleerde licentie, pin, NOTICE, security- en API-/datarechtencheck | Niet voor iedere capability een nieuw framework |
| D16 | Één financiële berekeningslaag voedt Forecast, Scenarios, Drivers, Workforce, Budget en financiële statements; afgesloten actuals immutable | Geen inconsistent rekenwerk in browser/agent |
| D17 | Twee herkenbare fictieve demo-organisaties uit eerdere mock-/seedcontext: **Cedarline Group** en **Qarnet Energy Group**; eigen valuta, schalen, entiteiten, rollen en data | Nooit de eigen demodata als echte peerfilings presenteren |
| D18 | Screenshots zijn referenties en de conceptuele V48/M02/M05/M11/M12-specs zijn requirements; repositorycode is bewijs van wat werkelijk bestaat | Voorkom hallucineren over werkende features |

**Conflictregel:** Als oudere documenten vijf stappen voor alle projecten voorschrijven, geldt nu D08. Als oudere documenten aparte `Driver Library` en `Driver Impact` tabs voorschrijven, geldt nu D05. Als oudere specs `Dashboards → Planning` als eerste view tonen, geldt nu D03. Als oude versie-informatie afwijkt van de huidige broncode, test tegen actuele repo HEAD en markeer de afwijking.

## A2. Definitieve scope en grenzen

**IN SCOPE:** module packaging, Dashboard Overview/navigatie, Cockpitprojecties, 4 dashboards, 5 Planning-tabs, 7 workflowtemplates, wizard, Work/agentkoppeling, 10 popupfamilies, forecastingwidgets en publicatie, Scenario Engine met vier capabilities, geïntegreerde P&L/BS/CF, budgetcontrole/actuals-diagnostiek, personeelsplanning, peerbenchmarking en jaarlijkse rapportextractie, Admin, rollen, FP&A Head override, AI post-gate-review, demo-data, tests, observability, documentatie en open-source hergebruik.

**NIET automatisch gerealiseerd door deze spec:** live SAP/Oracle/SharePoint/ERP-connectors zonder toegangsgegevens; wettelijke goedkeuring namens mensen; boekingen in bank/ERP zonder gecertificeerde connector; volledige wereldwijde peers-data; automatische causale claims uit correlaties; niet-gelicentieerde jaarverslagredistributie; live modellen/solvers die nog niet in repo zijn getest.

## A3. Grondslagen implementatiestatus

Gebruik overal exact één van: `VERIFIED_EXISTING` (broncode en pad gevonden), `VERIFIED_RUNNING` (test uitgevoerd en geslaagd), `PARTIAL`, `PROPOSED`, `BLOCKED_EXTERNAL`, `NOT_ASSESSED`. Een aanwezige dependency betekent nooit automatisch `VERIFIED_RUNNING`. Voor iedere feature onderhoudt Claude een tabel `feature_id → file(s) → API/service → test → result → screenshot → status → commit`.

---

# B. REPOSITORY-FIDELITY EN MODULE PACKAGING

## B1. Gecontroleerde platformintegratiepunten

| Bestaande voorziening | Bronpad (`Agentic-AI-over-BI`) | Status/aanpak |
|---|---|---|
| Module discovery/summary | `modules/_platform/registry.py` | `VERIFIED_EXISTING`; laadt `modules/<id>/module.yaml` |
| Module data/dashboard/agents-contract | `modules/_platform/contract.py` | `VERIFIED_EXISTING`; uitbreiden zonder te breken |
| Organisatietoegang | `auto_ontology/server/tenancy.py` | `VERIFIED_EXISTING`; `require_module()` combineren met FP&A resource ACL |
| Module Admin | `frontend/components/admin/AdminModules.tsx` | `VERIFIED_EXISTING`; on/off, startdash, periodes, numerieke thresholds, reden |
| Modules/dashboards Admin API | `auto_ontology/server/packs/admin.py` | `VERIFIED_EXISTING`; dashboard audience, org settings, audit |
| Admin navigatie | `frontend/components/admin/AdminShell.tsx` | `VERIFIED_EXISTING`; Modules, People, Dashboards, Tools, Skills, Prompts, AI refresh, Predictive en Data |
| AI tools/skills/prompts | `auto_ontology/server/packs/library.py` | `VERIFIED_EXISTING`; organisatorische overrides met audit |
| Dashboards/SQL tiles | `auto_ontology/server/packs/dashboards.py`; `frontend/components/packs/PackDashboard.tsx` | `VERIFIED_EXISTING`; voor read-only tiles hergebruiken |
| Reusable Analyse popup | `frontend/components/packs/PackAnalysis.tsx`; `auto_ontology/server/packs/insights.py` | `VERIFIED_EXISTING`; evidence/AI-narratief voor tiles |
| Predictive pipeline + governance | `auto_ontology/server/predict/{pipeline,forecasts,explain,governance,insights,store}.py` | `VERIFIED_EXISTING`; model- en runreferenties hergebruiken |
| Forecast UI | `frontend/components/predict/{ForecastChart,ForecastWidget,DriversTab,WidgetStudio}.tsx` | `VERIFIED_EXISTING`; 80/95% bands/driveruitleg; publish placement nu vooral `forecasts` |
| Tasks | `frontend/components/tasks/{TasksView,TaskDetail}.tsx` | `VERIFIED_EXISTING`; koppelen via task/case/workspace ID |
| Generieke Spaces | `frontend/app/spaces`; `frontend/components/canvas/SpacesView` | `VERIFIED_EXISTING` als route; specifieke financiële gates/wizard `PROPOSED` |
| AI runtime en UX | bestaande chat/OpenUI/LangGraph/capability stack | hergebruik; per concrete interface repository verifiëren |

**Nu aanwezige direct/pinned dependencies (geen bewijs van live FP&A):** `statsforecast==2.1.1`, `duckdb==1.5.5`, `shap==0.54.1`, `mlflow-skinny==3.18.0`, `langgraph==1.2.11`, `statsmodels==0.15.0`. Frontend bevat React/Next.js en `@openuidev/*` packages. Test exacte versiecompatibiliteit vóór upgrades.

**Ontwerpbronnen tweede repo:** `full-spec/docs/spec/modules/M02_semantic_planning_model_and_calculation_engine.md`, `M03_budgeting_and_integrated_financial_planning.md`, `M04_forecasting_predictive_models_and_backtesting.md`, `M05_scenarios_sensitivity_and_optimization.md`, `M11_cash_treasury_and_working_capital.md`, `M12_integrated_statements_and_strategic_planning.md`, plus `full-spec/docs/spec/module-map-v48/01_planning_performance/01_04_scenario/CLAUDE_CONTEXT.md`. Deze hebben in bron veelal status `specified, implementation: not_assessed`; presenteer niet als runtimebewijs.

## B2. Voorgestelde mapstructuur

```text
modules/budgeting_fpa/
  module.yaml                          # loader ziet deze manifestvorm al
  README.md
  data/
    contract.yaml                      # semantische/logische objecten
    erd.mmd
    bindings/<tenant_id>.yaml          # echte organisatiedata naar contract
    fixtures/                          # uitsluitend fictieve/reviewed demo-data
  dashboards/
    planning.yaml
    budget_control.yaml
    actuals_variance.yaml
    peer_benchmarking.yaml
  agents/
    finance_review.yaml
    peer_analyst.yaml
    workflow_review.yaml
  prompts/
    analysis.md
    gate_final_review.md
    peer_extraction.md
    peer_review.md
    financial_summary.md
  skills/
    budgeting.md
    finance_verification.md
    benchmark_methodology.md
  evals/
    cases.yaml
    rubric.yaml
  tests/
    test_module_contract.py
    test_dashboard_access.py
    test_workspace_wizard.py
    test_postgate_review.py
    test_finance_rollforward.py
    test_forecast_widget_binding.py
    test_peer_lineage.py
  runtime/                             # PROPOSED: loader/extensions moeten worden gebouwd
    capabilities.yaml
    workflows.yaml
    widgets.yaml
    finance_model.yaml
    sector_kpis.yaml
    admin_settings.schema.json
    permissions.yaml

# Het bestaande centrale platform krijgt alleen noodzakelijke uitbreidingen:
# - typed FP&A config storage + admin view
# - capability registry/routes voor stateful commands
# - workflow engine/gate post-review hooks
# - shared widget placement registry + deep links
# - source/peer evidence adapter
# - server-side resource permissions/audit
```

Gebruik voor de bestaande eenvoudige SQL tiles het huidige dashboard-YAML. De huidige `contract.py` valideert niet automatisch `runtime/workflows.yaml` of `runtime/widgets.yaml`: schrijf daarvoor een **expliciete, versieerbare extensieloader** met schema-validatie, tests en fail-closed gedrag. Introduceer geen mappen en claim niet dat Frontier ze al leest.

## B3. Minimaal manifest, in huidige vorm

```yaml
id: budgeting_fpa
title: Budgeting & FP&A
functions: [finance, executive]
description: Governed budgeting, forecasting, scenarios, workforce, control, variance and peer benchmarking.
dashboards: [planning, budget_control, actuals_variance, peer_benchmarking]
periods:
  - {value: month, label: Month}
  - {value: quarter, label: Quarter}
  - {value: ytd, label: Year to date}
  - {value: year, label: Year}
default_period: month
```

Dit manifest registreert de module maar *nog niet* de complete stateful UX. Dashboard Overview is een **navigatieview**, niet per se een vijfde businessdashboard of extra SQL-dashboarddefinitie. Gebruik één stabiel modulepad: `/dashboards` opent overview voor geautoriseerde FP&A-gebruikers; `/dashboards/planning`, `/dashboards/budget-control`, `/dashboards/actuals-variance`, `/dashboards/peer-benchmarking` als **voorgestelde routes** (de huidige renderer heeft onder andere `[id]`, dus routecompatibiliteit onderzoeken). Voorkom breuk van andere modules.

## B4. Module-activering en deactivering

1. Admin kiest `Modules → Budgeting & FP&A → Enable`.
2. Backend valideert manifest, versiecompatibiliteit, benodigde capabilities, migrations en secrets-vrije bindings.
3. Admin selecteert organisatieprofiel, entiteiten, boekkalender, valuta/schaal, datasource mapping en finance policies.
4. Configureer dashboards, business functions, resource roles, dashboard audiences, module-feature flags en workflowtemplates.
5. Run data contract tests, financiële reconciliaties, ten minste één scenario smoke run, peer extract smoke indien ingeschakeld en role/tenant isolation.
6. Activeer alleen de valide, toegestane subfuncties; ontbrekende mapping = duidelijke `Needs setup` state, nooit verzonnen cijfers.
7. Schrijf `tenant_module_configuration_version`, actor, timestamp, reason, checks en rollbackreferentie naar audit.
8. Disable sluit routes/exports/tools/agent retrieval voor die tenant, stopt nieuwe runs, beheert bestaande taken volgens retentionbeleid, **bewaart** officiële snapshots, besluiten en logs.

---

# C. GLOBALE UX, VISUELE REGELS EN NAVIGATIE

## C1. Algemene vormgeving (screenshots zijn leidend)

- Lichtgrijze/gebroken-witte Frontier-werkruimte, subtiele witte cards, compacte typografie, zwarte primaire tekst, gedempte onderschriften, blauwe actieve voortgang en rood voor echte blokkades.
- Linker rail: Home, Dashboards, Work, Projects, Agents, Personal, Settings. Admin is aparte beheerervaring; niet mengen met businesscockpit.
- Landscape desktop als eerste doel (bijv. 1440×900 en 1366×768). **Zo min mogelijk scrollen op de hoofdoverzichten**; meer detail in zijpanelen, expansie en modals. Niet koste wat kost microtekst gebruiken. Responsive bij 1024, 768 en mobiel met toegankelijke scroll/stack.
- Bovenaan context: organisatie/bedrijf, entiteit/BU, actuals to, boekperiode, budget/forecast/scenarioversie, valuta en schaal, filterstatus en Export.
- UI-labels uitsluitend als ze betekenis dragen: `AI` op modelgedreven output, `Draft`, `Reviewed`, `Approved`, `Blocked`, `Stale`, `Simulated`; toon geen decoratieve badges op ieder element.
- Kleine tiles zijn **door klik/Enter/Space openende detailoppervlakken** met focus-state; geen interactieloze pseudo-links. Eindgebruikers krijgen businessbetekenis, niet interne run-ID's als dominant label.
- Grafieken hebben tooltips, as-eenheden, baseline, cutoff, bronstatus; tabel heeft aanpasbare kolommen, drilldown en export volgens rechten.
- Nooit twee onafhankelijke widgetimplementaties van dezelfde forecast. Pop-up houdt initiële filters, scope en datasetversie vast.
- Cijfers/tellingen in mockups zijn illustratief. Bij realistische fixtures afleiden uit dezelfde bronrecords: geen handmatig verschillende counts van ‘2’ versus ‘3’ open Distribution-variances zonder afwijkende scope/meetmoment.

## C2. Definitieve hoofdroutekaart

| Globaal scherm | Eerste view | Doel |
|---|---|---|
| **Home** | Cockpit | Prioriteiten, relevante AI-inzichten, taken, projecten |
| **Dashboards** | **Dashboard Overview** (*NIEUW*) | Eerste tile-overzicht van de vier dashboards |
| **Dashboards / Planning** | Budget / laatst geopende tab volgens ingestelde startvoorkeur | Budget, Forecast, Scenarios, Workforce, Drivers |
| **Dashboards / Budget Control** | budgetpositie | Verplichtingen, PR/PO, budget transfers |
| **Dashboards / Actuals & Variance** | financial performance | Materiële afwijkingen en verklaringen |
| **Dashboards / Peer Benchmarking** | peer overview | Genormaliseerde jaarverslagvergelijkingen |
| **Projects** | projectcard-overzicht | Zeven governable workspace-types, taken/gates |
| **Work** | mijn taken | Agent Workforce + toegewezen menselijke taken |
| **Agents** | persoonlijke Finance Sidekick | Vragen, onderzoeken, scenario-acties, onderbouwde antwoorden |
| **Personal** | gebruikersvoorkeuren | Mijn dashboards, voorkeuren en toegestane tools |
| **Admin** | bestaande aparte Admin-console | Modules, mensen, toegang, data, tools, predictions, governance |

## C3. NIEUW — Dashboard Overview als eerste tab/scherm onder Dashboards

**Doel:** gebruiker ziet niet direct Planning. Navigatie onder Dashboards begint met een leesbaar overzicht van ALLE vier geautoriseerde dashboards; een tile is een compacte preview van inhoud, niet alleen een naam.

**Layout (desktop):**

```text
DASHBOARDS                                      ← Prev   View 1 / 5   Next →
All dashboards  |  Planning  |  Budget Control  |  Actuals & Variance  |  Peer Benchmarking
[Company]  [Scope]  [Period]                  [Customize (if allowed)]

+---------------------------+  +---------------------------+
| Planning                  |  | Budget Control            |
| [Budget] [Forecast] [...] |  | Available / Committed     |
| 3 compact KPI/previews    |  | exception count / trend   |
| Open dashboard       →    |  | Open dashboard       →    |
+---------------------------+  +---------------------------+
+---------------------------+  +---------------------------+
| Actuals & Variance        |  | Peer Benchmarking         |
| Variance delta / open     |  | Peer count / coverage     |
| explanations / trend      |  | Reviewed median / status  |
| Open dashboard       →    |  | Open dashboard       →    |
+---------------------------+  +---------------------------+
```

**Tile contract:** `dashboard_id`, `title`, `one-line question`, `owner_module`, `audience`, `has_access`, `enabled`, `preview_metrics` (max drie), `preview_asof`, `status`, `preview_chart` (optioneel), `primary_deep_link`, `data_quality_label`. Previewwaarden komen uit dezelfde autoritatieve backend/tenant-scope als het doel-dashboard; geen dubbele hardcoded aantallen. Voor Peer zonder geautoriseerde dataset toon `Needs data` of `Not reviewed`, geen nul als schijnfeit.

**Pijlnavigatie — expliciet gedrag:**
- Twee zichtbare pijlen `←` en `→` in de dashboard-header. De navvolgorde is `All dashboards (Overview) → Planning → Budget Control → Actuals & Variance → Peer Benchmarking`, beperkt tot geautoriseerde bestemmingen en Admin-displayorder. **Op Overview is `←` disabled en `→` opent Planning (of de eerste toegestane bestemming).** Binnen een dashboard opent `←` de vorige bestemming (vanuit het eerste dashboard terug naar Overview) en `→` de volgende. Bij het laatste dashboard is `→` disabled. Default is **niet-circulair**, zodat de pijlen altijd voorspelbaar één positie navigeren; geen springen van Overview naar het laatste dashboard.
- De bovenste tabstrip `All dashboards | Planning | Budget Control | Actuals & Variance | Peer Benchmarking` is een alternatieve directe route. Tiles en pijlen wijzen naar dezelfde route/state.
- `Escape` sluit pop-up (niet het dashboard); `ArrowLeft/ArrowRight` navigeert alleen als de dashboardselector focus heeft, niet terwijl een slider, grafiek, tabel of editable input focus heeft. De zichtbare knoppen blijven volledig muis-/touchbedienbaar.
- Aanwezige filters (`tenant`, `entity`, `period`, `currency`, `version`) worden alleen overgedragen als het doel deze ondersteunt; niet-bestaande filters worden gereset met een zichtbare melding. Tenant/role access wordt opnieuw op backend gecontroleerd.
- Dashboarddeep-link opent gekozen dashboard direct. Klik op `Dashboards` in linker rail opent altijd Overview, niet de laatst gekozen child; browser Back behoudt history.
- Als maar één dashboard toegankelijk is, toon één tile en disabled pijlen. Als geen dashboards toegankelijk zijn, toon nette empty state met contact beheerder; niet alle dashboards tonen als fallback.
- Overview op desktop 2×2 kaarten; tablet 2×2/2×1; mobiel 1 kolom. Card heeft altijd toegankelijke titel/link, zichtbaar focusring en scree-readerbeschrijving.

**Test UI-OV-01:** aanklikken van elk van de vier tiles resulteert in identieke navigatie naar dezelfde dashboardcontent als tabstrip/arrow. **Test UI-OV-02:** geautoriseerde dashboardset bepaalt zowel tiles als pijlen; geen zicht op niet-toegankelijke data. **Test UI-OV-03:** klik op hoofdmenu Dashboards keert altijd terug naar Overview. **Test UI-OV-04:** keyboard/sliders conflicteren niet. **Test UI-OV-05:** display order en eigen enabled dashboards via Admin werken.

## C4. Home / Cockpit — exact behouden en verrijken

| Visueel blok screenshot | Tile-inhoud | Details/popup/actie |
|---|---|---|
| **PRIORITIZATION** | 2 prioriteitstiles: `Material variances open`, `Submissions outstanding`; hoeveelheid, trend vs vorige peildatum, tijd/scope | Klik opent gefilterde caselijst of budgetinzendingen |
| **YOUR PROJECTS** | Kaarten/regels voor `Distribution centre automation` (blocked), `FY2027 budget`, `Q4 rolling forecast`, `Distribution driver staffing`; mini-progressbar, actuele stap, blocker, `View all projects` | Link naar workspace-detail met EXACTE huidige gate en versie |
| **Distribution of open variances across the Group** | keuzeknop `Bar` / `Pie` (donut), totalen en BU-aandelen | Klik segment filtert Actuals & Variance; toont denominator en meetmoment |
| **AI INSIGHTS — Business unit in focus** | Selecteer BU, bullets met evidence over omzet, personeel, fuel/freight of submission; Recommendation, besluitrol, `Ask the agent` | Context naar Sidekick; AI-conclusies als voorstel en bronlink |
| **INSIGHT CARDS** | 4 screenshottypen: Revenue below plan; Budget submissions late; Forecast model beats baseline; A scenario breaches minimum cash | `Analyse` pop-up met grafiek, severity, why flagged, actions, evidence |
| **TASKS** | Revenue variance review; chase Shared Services budget; model review; approve 3 driver positions; status, deadline, `Open` | Task Detail, linked workspace/case/gate |
| **FP&A HEAD — Approval Queue** | extra compacte tile met pending gate approvals, postgate agent findings, override requests, stale approvals | Gefilterde beslislijst, geen nieuw hoofdscherm verplicht |

Alle resultaten zijn entiteit/periode/versie-gefilterd; tonen exact waarom tile 'kritiek' of 'active' is. De `AI`-label wordt alleen gebruikt wanneer een engine of agent aantoonbaar model-/AI-output produceerde.


# D. DASHBOARDS — VOLLEDIGE SCHERMINVENTARIS

## D1. Universeel dashboardkader

**Header:** breadcrumbs `Dashboards / [Name]`, compacte vorige/volgende pijlen, bedrijfs- en scopefilter, periode, actuals-cutoff, `Budget/Forecast/Scenario version`, currency/scale, `Export`, desgewenst `Ask the agent`. `All dashboards` altijd binnen één klik terug.

**Desktop grid:** maximaal vier hoofd-KPI's in de eerste rij, één primaire visualisatie plus één compacte zij-analyse, daaronder hoogstens een beperkte lijst of gegroepeerde tabel; scroll waar nodig binnen tabel. Popup/inspector gebruikt 35–50% rechter paneelbreedte, behoudt de achtergrondcontext. Een multi-statement planningtabel mag groot zijn, maar staat in de Forecast-tab en niet in het Dashboard Overview.

**Iedere KPI-tile:** label, waarde/eeneheid, delta/vergelijken met, periode, actual/budget/forecast/tag, status, klikbaar open details. Tooltip/caption voor berekeningsdefinitie; `AI` label als modeloutput. `No data`, `Stale`, `Draft`, `Reviewed`, `Simulation` worden nooit als officiële actuals vermomd. Drilldown volgt entity/account/transaction/driver/bewijs en bijbehorende access scope.

## D2. Dashboard 01 — Planning (vijf tabs)

### D2.1 Budget

**Vier tiles:** `Group target`, `Submitted proposal`, `Gap to target`, `Open submissions` (of goedkeuringsstatus binnen relevante scope). **Primaire widget:** maandelijkse budgetregels met entiteit, BU, kostenplaats, budgetcode/rekening, budget owners, voorstel vs groepsdoel vs geldende approved reference en verschil. Filter op jaar, budgetversie, BU, eigenaar, valuta. **Klein tweede blok:** inzendingsstatus per unit en materiële gaps (top vijf).

**Acties:** `Edit draft` (alleen eigen scope/werkversie), `Spread`/allocatie met gecontroleerde rounding, `Open line analysis`, `Challenge owner`, `Link to Jaarbudget`, `Submit`. **Popups:** `Budget Line Inspector` (trend, formule, bronregels, owner, opmerkingen), `Submission Review` (volledigheid/versie), `Reconciliation` (top-down vs bottom-up), `Approval & Override` alleen bevoegde rol.

**Back-end logica:** top-down groepsdoel en bottom-up units verschillen zichtbaar; geen automatisch plug. Goedgekeurd jaarbudget is bevroren referentie. Budgetversies en datacutoff expliciet. FTE/HR-budget en investeringen verwijzen naar gedeelde modellen, zonder dubbel tellen.

### D2.2 Forecast

**Vier tiles:** `Revenue year-end`, `EBITDA year-end`, `Closing cash`, `Forecast quality` (of beschikbaarheidsstatus). **Primaire widget:** bestaande `Forecast / Drivers / Model`-widget, ingebed binnen financiële forecasting. Forecast subtabs:

1. `Forecast`: actual historical line + approved prediction + prediction intervals, cutoff marker, geselecteerde horizon, vergelijkt met budget; gebruikte data/run en `Model Passport`.
2. `Drivers`: belangrijkste voorspeldrivers en maandelijkse bijdrage/waterfall die exact optelt; historische decompositie apart labelen van externe businessdrivers.
3. `Model`: modelnaam, versie, eigenaar, dataset snapshot, training cutoff, rolling backtest, baseline, bias, WAPE, intervaldekking, validatie, risicoklasse, approval en geldigheid; lege state bij ontbrekende evaluatie.

**Financial Forecast view:** geïntegreerde maandtabellen P&L, balans en indirecte cashflow, actuals links van cutoff (immutable), 12 toekomstige maanden en aparte FY end; revenue/COGS expand per BU. B/S balans per maandultimo, Cash Flow per periode met opening/closing cash, WC, capex, debt, cashbeforefinancing, facility draw/repay, cashfloor gap. Alle drie statements gebruiken dezelfde snapshots, entiteiten en calculatielaag.

**Mini-inspectors:** klik `Inventory`/`Cash & bank`/`Revenue` voor y/e waarde, budgetverschil, maandtrend, berekening, interne/externe drivers en evidence. **Acties:** `Ask about forecast`, `Open in Scenarios`, `Compare model`, `Link to Forecastcyclus`, `Publish widget` voor bevoegde Admin/publisher. `Approved model` ≠ automatisch `approved outlook`.

### D2.3 Scenarios

**Vier tiles:** `Revenue`, `EBITDA`, `Net profit`, `Closing cash`, elk baseline → scenario → delta; badge `feasible/infeasible` bij echte constrainttest. **Hoofdblok:** Base/Upside/Downside/Custom scenarioselector, baseline & scenario tijdslijnen. **Side tile/compact controls:** bedrijfsdrivers volume, prijs, COGS %, inflatie, DSO; bedrijfssector kan extra geconfigureerde drivers hebben. Wijzigbare ranges, effective month, scope en eenheid zichtbaar.

**Acties:** `Reset to baseline`, `Preview impact`, `Save as scenario`, `Open sensitivity`, `Compare scenarios`, `Submit for decision`, `Ask the agent`. `Save` legt een branch met basisrun + deltas vast, verandert nooit het goedgekeurde plan. Onopgeslagen sliderpreview is ephemeral en niet zichtbaar als officiële forecast.

**Advanced modal/secondary views:** one-way/two-way sensitiviteit (tornado/heatmap), stress tests, Monte Carlo distributies (alleen met echte ingestelde correlaties/verdelingen), constraints & risk (cashfloor, borrowing, capacity), scenariovergelijking met tradeoffs en feasible status. Geen extra hoofdnavigatietabs voor deze methoden. **Model semantics:** forecastprediction plus businessimpact is twee verschillende concepten; SHAP-score ≠ bewijs van causale financieelmodelwijziging.

### D2.4 Workforce

**Vier tiles:** `Opening FTE`, `Closing FTE`, `Personnel costs`, `Revenue per FTE`. **Primaire tabel/grafiek:** afdeling × maand met opening FTE, hires, attrition, transfers, closing FTE, gemiddelde bezetting, salaris, benefits, bonus, accrued costs, cash payments en plan/actual-koppeling.

**Acties:** `Plan hire`, `Edit position` (alleen HR/bevoegde planner), `Compare hiring options`, `Open cost impact`, `Link to Personeelsplan`. **Popups:** Position Detail, Hiring Options, Workforce Cost Impact, Approval.

**Formules:** `closing_fte_t = opening_fte_t + hires_t - exits_t + internal_transfers_in_t - internal_transfers_out_t`; `opening_fte_(t+1) = closing_fte_t`. Loonkosten over gemiddelde/gewerkte FTE conform gekozen payroll policy; betaalmomenten kunnen afwijken van kostenherkenning. Persoonsgebonden salarisdetails uitsluitend voor HR-grants; algemene Finance ziet aggregates. Afgesloten maanden immutable.

### D2.5 Drivers — gecombineerde library + impacttest

**Vier tiles:** `Active drivers`, `Changed assumptions`, `Financial impact`, `Pending reviews`. **Register:** sections `Cost & Inflation`, `Working Capital Policy`, `Capital & Financing` plus Revenue/Operations en Workforce drivers (waar geconfigureerd). Per driver naam, owner, waarde, eenheid, formula/exposure, ingangsdatum, geldige grenzen, bron/vintage, geraakt KPI/account, huidige versie, status. **Testpaneel:** selecteer driver en wijzig testwaarde/effective month; toon `Current plan / Adjusted plan / Difference` in P&L, B/S, cash/ratio's, met impactpermaand.

**Acties:** `Test value`, `Reset`, `Record change` (oude/nieuwe waarde, reden en actor vastleggen in werkversie), `Open dependency path`, `Open in Scenarios`. De `Drivers`-subtab *in Forecast-widget* verklaart één predictive model; de hoofd-`Drivers`-tab beheert businessaannames voor werkelijke financiële scenario's; deel alleen metadata/IDs waar semantisch passend, niet dezelfde resultaten.

## D3. Dashboard 02 — Budget Control

**Vier tiles:** `Approved budget incl. transfers`, `Booked actuals`, `Open commitments`, `Available budget` (risicotelling als kleine badge of vijfde compacte prioriteit wanneer gebruikerslayout toestaat).

**Hoofdblok:** budgetpositie en uitputting per entity/cost center/project/budgetcode; PR → PO → GR/invoice/GL als gekoppelde source lineage, geboekt/niet-geboekt restant en niet-gematchte posten. **Tweede blok:** top overspend/underuse/near-exhausted exceptions, budgettransferdossiers.

**Acties/popup:** PR/PO Detail, Commitment Reconciliation, Budget Transfer (source/destination, amount, before/after, reason, impact, approver), Case/Task en Audit Evidence. Cash impact kan getoond worden, maar verplichting/budgetreservering ≠ cashbetaling. Policy bepaalt of open PR reserveert; PO en daadwerkelijke boekingen mogen niet dubbel tellen. Partial matches, cancellations en reversals ondersteund.

## D4. Dashboard 03 — Actuals & Variance

**Vier tiles:** `Actuals`, `Budget/forecast variance`, `Open explanations`, `Reconciliation status`. **Hoofdblok:** actual vs budget vs forecast vs last year per maand/YTD/kwartaal met grootste afwijkingen en waterfall (prijs, volume, mix, kosten waar data ondersteunt). **Tweede blok:** top exceptions/anomalies met owner, status, materiality en `Analyse`.

**Acties:** drilldown via BU → account → cost center → GL/source row; `Open variance case`, `Assign task`, `Draft explanation`, `Add evidence`, `Link to Maandrapportage`. Root-cause uitleg scheidt berekende contributions van onbewezen causale hypothesen. Closed actuals blijven onveranderd; herlevering levert nieuwe bronvintage / gecontroleerde restatement.

## D5. Dashboard 04 — Peer Benchmarking

**Vier tiles:** `Peer companies`, `KPI coverage`, `Sector position / not comparable`, `Reports reviewed` (geen fictieve percentielen als de sample niet voldoet). **Hoofdvisualisatie:** eigen bedrijf versus peer median + P25/P75 waar voldoende geldige punten, periode-/accounting-basis, per KPI en sector. **Tweede blok:** `Peer Insights` met rapportbewijs, ontbrekende definities en vergelijkingsoordelen, en `Source freshness`.

**Filters:** eigen company/entity (alleen indien gerapporteerd vergelijkbaar), `peer basket`, sector/subsector, geografie, reporting year/period, accounting basis, sector KPI set, review status, display currency. **Views in één dashboard:** Overview, Financial KPIs, Sector KPIs, Trend & Methodology (mag compacte secundaire toggle zijn, geen afzonderlijke hoofddashboards). **Acties:** `Inspect metric`, `View annual report evidence`, `Edit peer basket draft`, `Request validation`, `Export benchmark`, `Open in Scenarios` (altijd expliciete hypothetische shock, nooit zonder review automatisch benchmark als nieuwe driver instellen).

**Popups:** peer selection/eligibility, Metric Detail incl. numerator/denominator/normalization, Annual Report Evidence (page/fact tag/source + original vs normalized), Exclusion Reason, Peer Review Approval. De exacte sector KPI-catalogus staat in sectie K.

## D6. Cross-screen navigatiecontract

- Iedere data-click bevat minimaal `tenantId`, `objectType`, `objectId`, `scope`, `period`, `referenceVersion` en `returnTo` (geen onbeveiligde token in URL).
- Home insight → dezelfde Analysis modal als dashboard tile, met behoud van filter, bewijsvintage en deeplink naar workspacecase.
- Forecast chart → model/details of `Open in Scenarios` met een **expliciet gesnapshote** run; geen stille herberekening van vorige approved forecast.
- Scenario violation → Cockpit insight → scenario Inspector → Forecastcyclus gate/agentreview → menselijke beslissing.
- Peer gap → Annual Report Evidence → Peer Review workspace (indien review vereist) → optioneel hypothetische driver impact.
- Widget close → huidige pagina/scope blijft intact. Onbevoegde deeplink geeft server-side 403/404 volgens privacybeleid, nooit fallback naar 'all'.

---

# E. SHARED TILE/WIDGET/POP-UP SYSTEM

## E1. Hergebruik bestaand, breid via getypeerde contracten uit

Geen nieuwe generative-UI-stack. Hergebruik `PackDashboard`, `PackAnalysis`, bestaande OpenUI, `ForecastChart`, `ForecastWidget`, `DriversTab` en `WidgetStudio`. `WidgetStudio` toont in gecontroleerde code momenteel vooral publicatie naar `forecasts`; voeg exact geteste nieuwe placements toe: `cockpit`, `planning.forecast`, `planning.scenarios`, `workspace.forecast_cycle`, `workspace.budget`, `actuals_variance`, `peer_benchmark`, `agent.result` (alleen waar betekenisvol). Dit zijn PROPOSED identifiers, geen bestaande API-values.

**Shared widget definition:**

```json
{
  "widget_id": "fpa.forecast.revenue.v1",
  "component": "ForecastWidget",
  "module_id": "budgeting_fpa",
  "data_source_type": "approved_prediction_run",
  "forecast_run_id": "<server-resolved-run-id>",
  "model_version_id": "<server-resolved-model-version>",
  "dataset_snapshot_id": "<server-resolved-data-snapshot>",
  "context": {"tenant_id": "<resolved>", "entity_id": "<resolved>", "period": "<selected>", "currency": "<resolved>"},
  "variant": "line_with_intervals",
  "allowed_placements": ["planning.forecast", "cockpit", "workspace.forecast_cycle"],
  "published_at": null,
  "published_by": null,
  "access_policy_ref": "<server-resolved>"
}
```

De placeholders staan voor **backend-resolved waarden**; code mag ze niet letterlijk als klantdata publiceren. Valideer versie/tenant/context vóór render en vóór export. Widgetcomponent maakt nooit zelfstandig financiële impact-berekeningen; dataadapter levert gecontroleerde facts.

## E2. Widgetcatalogus (herbruikbaar)

| Widget-ID (voorgesteld) | Visualisatie | Engine / data | Screens / popup |
|---|---|---|---|
| `kpi.number` | compacte KPI + delta | Semantische KPI query | Home, Overview, alle dashboards |
| `trend.actual_budget` | lijnen/bars, cutoff | BI / Data Products | Budget, Actuals, pop-up |
| `forecast.chart` | forecast + 80/95% bands | Existing Predictive `run_id` | Forecast, Cockpit, Projects |
| `forecast.drivers` | ranked importance, diverging timeline, waterfall | Existing prediction explanation | Forecast-widget Drivers-tab |
| `forecast.model` | model passport, backtest/coverage | Predictive Governance | Model-tab/popup |
| `planning.driver_impact` | Current / Adjusted / Delta | Financial Calculation Engine | Planning Drivers, Scenarios |
| `scenario.compare` | KPI grid + trend overlay | Scenario Engine + financial model | Scenarios, Projects, pop-up |
| `scenario.sensitivity` | tornado / 2-way grid | Sensitivity service | Scenarios advanced popup |
| `scenario.risk` | distribution/constraint status | Monte Carlo/constraint service | Scenarios advanced popup |
| `finance.three_statements` | integrated monthly P&L/BS/CF | shared planning model | Forecast / Scenario Inspector |
| `workforce.headcount` | FTE movement and expense | Workforce/Finance engine | Workforce, Personeelsplan |
| `budget.commitments` | budget position + PR/PO reconciliation | Commitment service | Budget Control, workspace |
| `variance.bridge` | explained difference/waterfall | BI & Digital Diagnostics | Actuals, Cockpit, popup |
| `peer.comparison` | company vs median/quartiles | Reviewed Peer KPI snapshot | Peer Benchmarking, popup |
| `peer.evidence` | source/fact/page/method | Peer Source service | Annual Report Evidence |
| `workflow.progress` | dynamic 3–6+ steps and gate states | Governed Workflow service | Projects, Workspace Detail |
| `agent.review_status` | pass/advisory/blocker | Agent Review results | Post-gate review drawer, Head queue |

## E3. Vaste uniforme analysepopup (bestaande ECL-ref behouden)

1. **Header:** titel, entiteit/BU, periode, versies, vergelijking, severity/status, close.
2. **KPI strip + dezelfde chart/tabel** als bronkaart met identieke data en filters; geen toevallig andere telling.
3. **One-sentence finding** (modelregel/datafeit vs AI-hypothese zichtbaar onderscheiden).
4. `Why is this flagged?` oorzaak-/contributielijst, formule/drempel.
5. `Recommended actions` voorgesteld met daadwerkelijke beslisrol; AI schrijft geen approve/publish.
6. `View evidence / Hide evidence`: source ID, dataset, versie, invoervelden, calculation, metrical definition, time, document page/tag.
7. `Refresh analysis`: nieuw alleen bij veranderde bron-/model-/promptversie; bewaar vorige review en verwijzingen.
8. `Ask the agent`, `Open related task`, `Open workspace`; enkel zichtbare toegestane acties.

**Overige dialogen:** Budget Transfer, Record Driver Change, Financial Line Inspector, Scenario Compare, Model Passport, Workforce Position/Hiring Options, Submission & Approval, Override Reason, Agent Final Review, Annual Report Evidence, Peer Selection & Methodology, New Project Wizard. Iedere modal is een formeel component met toetsenbordfocus, esc/close, juiste aria-labels, error state, en SSR-hydration-controle; nooit slechts screenshotdecor.

## E4. Forecast-widget integratiecontract (kritiek)

- Source-of-truth: bestaande Predictive service beheert `model_version_id`, `forecast_run_id`, `dataset_snapshot_id`, `as_of`, point predictions, `lower_80/upper_80/lower_95/upper_95`, metric, units/currency, backtest met sample/horizon en official status.
- `Forecast`-tab toont **historical actuals, predictive line, 80/95%-bands** als beschikbaar; intervallen nooit geclaimd als gegarandeerd of gekalibreerd zonder tests.
- `Drivers`-tab leest de **opgeslagen modelverklaring** bij dezelfde run. Voor statistical univariate model geen zakelijke driver fabricated; toon level/season/trend/adjustment als decomposition.
- `Model`-tab leest model governance, geen gefingeerde approval.
- `Open in Scenarios` verstuurt `base_snapshot_ref` en vertaalt selecteerbare zakelijke drivers naar planning-model drivers met officiële mapping; ontkoppelde predictors worden als read-only explanation getoond.
- Op scenarioresultaat toon baseline, changed scenario, financial-impact run ID en eventueel predictive model ID apart. Eén scenario mag voorspelmodel opnieuw aanroepen **alleen als expliciet geconfigureerd en gereviewd**; default scenario rekent business assumptions door via planningmodel.
- Admin WidgetStudio publiceert alleen goedgekeurde widgets; viewing honour scope; withdraw laat historisch besluit intact.


# F. PROJECTS / GOVERNED WORKSPACES

## F1. Projects overzicht (screenshot 1:1 qua structuur)

**Header:** `PROJECTS` · `Where the planning work is done together`, toelichting: chats, people, tasks, decisions and files around one piece of work, project references planning rows and never owns copies. Rechts `Workflows` en `+ New project`.

**Workspacecards:** titel, eigenaar, proces-/objecttype, korte omschrijving, status (`active`, `blocked`, `awaiting review`, `completed`), horizontale dynamische voortgangstijdlijn met proceslabels, huidige stap blauw, afgeronde stappen donker, echte blocker rood, toekomstige stappen gedempt, onderaan open taken + deelnemers. Behoud screenshotvoorbeelden `Distribution centre automation` (blocked wegens ontbrekend benefit evidence), `FY2027 budget`, `Q4 rolling forecast`, `Distribution driver staffing`; demo-setup berekent counts uit taken, niet uit handgecodeerde woorden.

**Belangrijk:** een kaart kan **3, 4, 5, 6 of meer** processtappen bevatten; aantal is templateconfig, niet vijf vaste SVG-cirkels. Gebruik responsieve compacte tracker met horizontale scroll/tooltip bij veel stappen. **Gate-icon** en laatste agentreview zijn zichtbaar via marker/statusdetail per toepasselijke stap. Voor iteratieve stappen ondersteun `rework` zonder deze als extra statische processtap toe te voegen.

**Filterset:** module, type, entiteit/BU, eigenaar, mijn rol, status, urgentie, boekjaar, deadline. Bij selecteren mag lijst overgaan naar kaartdetails of workspace; `View all` alleen indien rol. `Workflows` opent templatecatalogus (read-only voor gebruikers, editable via Admin bevoegdheid).

## F2. Workspace Detail — standaardlayout voor ALLE typen

**Topbar:** workspace titel, type, status, company/entity/period, owner, baseline/version, linked financial object, deadline, `Share` (binnen scope), `Open source dashboard`. 

**Bovenste processtrip:** dynamische stappen met owner/ETA/gatestatus; klik op stap opent step detail. Gate-decision en `Agent final review` zichtbaar in mini status (bijv. `Approved · AI review passed` of `Approved · AI finding pending`).

**Compacte hoofdsectie:** `Current step` (titel, actie, status, verantwoordelijke, doel, berekende evidence), primaire relevante widget (Budget lines/Forecast widget/Scenario comparison/Commitment match/Peer facts), `Exceptions & blockers` en gestructureerde `Action`.

**Rechter kolom of drawer:** `Tasks & people`, `Files & evidence`, `Decisions & approvals`, `Comments`, `Activity log`, `Version history` en `AI last review`; collapsible met snelkoppelingen. De projectpagina is een werkdossier, geen tweede planning database.

**Versiepaneel Budget/Forecast:** behoud zes onafhankelijke controls uit screenshots: `Input complete` → `Calculated` → `Reconciled` → `Reviewed` → `Approved` → `Published`. Deze controles zijn **niet identiek aan workflowstappen**. Een 4-stappenproject mag meerdere controles bevatten; `Agent final review` is een extra gate-policy/auditobject, geen verplichte zevende versiestatus.

**Workspace states:** `draft`, `active`, `blocked`, `awaiting_human_gate`, `postgate_agent_review`, `needs_rework`, `approved_pending_publish`, `published`, `completed`, `cancelled`, `archived`; statusovergangen zijn server-owned en auditbaar.

## F3. De zeven workflowtemplates — verschillende aantallen stappen

### W01 · JAARBUDGET (6 stappen)

| Stap | Taak/verantwoordelijke | Inputs → output | Gate + agent-final-review |
|---|---|---|---|
| 1. Set scope & targets | FP&A Head/lead + Data steward | company, entities, FY/calendar, actuals cutoff, top-down targets, budget owners → governed cycle | **G1** `Cycle scope ready`: FP&A Head kan accorderen; agent checkt missing entities/periods, definities en bronversie |
| 2. Collect submissions | BU budgethouders, FP&A analyst volgt op | templates, drivers, position/capex details, owner input, attachments → submissions | **G2** `Submissions complete or accepted exceptions`: agent checkt missing units, out-of-scope edits, thresholds, justification |
| 3. Calculate & reconcile | FP&A/finance calculation engine | bottom-up budgets, consolidated target → budget calc and gap bridge | **G3** `Financial consistency`: agent controleert boekings- en calibratie-/reconciliatiebewijs; harde enginecheck blijft doorslaggevend |
| 4. Challenge & revise | FP&A analyst/lead + budgethouders | scenario's, afwijkingen, tekstverklaringen → reviewed proposal | **G4** `Business review`: agent signaleert onbewezen aannames en unresolved actions |
| 5. Head approval | FP&A Head | exact ingediend budget en notes → signed decision | **G5** `Final approval`: **laatste agentreview van exacte beslisversie na Head approval**; een blocker houdt publicatie tegen |
| 6. Publish | FP&A publisher na passed review | frozen approved budget → published snapshot, control reference | **G6** `Publish verification`: agent controleert published vs approved hash, export/totals en publicatiestatus; bij mismatch release terugzetten |

**Output:** immutable `ApprovedBudgetVersion` en report/export; status `Published` pas na G6-final review en onafhankelijke publish verification.

### W02 · FORECASTCYCLUS (5 stappen, screenshotnamen behouden)

| Stap | Owner | Input/werk | Gate + agent-final-review |
|---|---|---|---|
| 1. Fix historical cutoff | Data steward | closed actuals, data vintage, forecast horizon, external available_at | **G1:** cutoff/data freshness/anti-leakage proof; agent controleert missing/late records |
| 2. Compare baselines & models | FP&A analyst / model owner | SeasonalNaive, suitable candidate models, rolling backtests, baseline WAPE/bias/coverage | **G2:** model policy; agent checkt compare fairness, horizons, confidence, model approval; model owner/validator blijft bevoegd |
| 3. Calculate scenarios | FP&A, Treasury voor cash inputs | approved forecast snapshot, selected assumptions, Base/Upside/Downside, finance impact, liquidity | **G3:** scenario completeness, BS/CF ties, cashfloor; agent final review na menselijke gate |
| 4. Release forecast | **FP&A Head** (finance release); afzonderlijk modelgoedkeurder indien nodig | documented model, assumptions, overrides, source hash, scenario decision | **G4:** Head approval + postgate agentreview; alleen valide release gaat naar publisher |
| 5. Monitor outcomes & drift | FP&A | later actuals, accuracy/drift, audit, review tasks | **G5** bij closure/monitoring checkpoint, agent checkt outcome measurement zonder historische forecast te muteren |

**Output:** published Outlook/Forecast snapshot + scenario selection + model/run evidence. Forecastmodellen behouden gespecialiseerde modelgovernance, niet automatisch vervangen door Head business signoff.

### W03 · BUDGETBEHEER (4 stappen)

| Stap | Owner | Werk | Gate + agent-final-review |
|---|---|---|---|
| 1. Register request / exception | Budgethouder of controller | case voor overspend, PR/PO mismatch of transfer, source/destination budgetcode | G1 intake bij vereiste volledigheid; agent checkt reden, source ids, double-counting risico |
| 2. Reconcile & assess | Controller | match PR/PO/invoice/GL, transfer before/after, free budget | **G2** controller review; agent checkt math, partial matches en policy |
| 3. Approve / override | **FP&A Head** | transfer/reconciliation decision en eventuele budgetrevisie | **G3** Head business decision; postgate agentreview controleert budget cap, exact bedrag en audit; hard limits blijven hard |
| 4. Apply & monitor | Finance system/budget publisher | versiegebonden interne budgettransfer of case closure, nooit externe ERP-post zonder connector approval | **G4** execution verification: agent checkt idempotency, applied amount en source acknowledgement |

**Output:** gereconcilieerde verplichting of approved transfer met na-/voorstandsvergelijking en immutable decision.

### W04 · MAANDRAPPORTAGE (5 stappen)

| Stap | Owner | Werk | Gate + agent-final-review |
|---|---|---|---|
| 1. Close & reconcile | Data steward + Controller | ERP/SAP/Oracle ingest, GL, balance, intercompany, duplicates, close snapshot | **G1** data completeness; agent checkt uitzonderingen, mapping, total ties |
| 2. Explain variances | FP&A, budgethouders | biggest variances, driver bridge, evidence, hypotheses | **G2** review explanations; agent checkt reason labels and citations |
| 3. Prepare management pack | FP&A | executive summary, charts, structured management pack, exports | **G3** content-ready; agent vergelijkt pack met released data/versies en taal |
| 4. Head sign-off | **FP&A Head** | final monthly review, escalations, reasons | **G4** Head approval + agent postgate review on exact pack version |
| 5. Publish & distribute | publisher | published pack, Excel/PPT, configured Arabic/English templates | **G5** published outputs vs approved snapshot, recipient/security, distribution acknowledgement |

**Output:** reproduceerbare management pack, inclusief optionele Arabische klantsjabloon; geen uitvinding van IFRS/Arabic content als bron ontbreekt.

### W05 · INVESTERINGSPROJECT (5 stappen)

| Stap | Owner | Werk | Gate + agent-final-review |
|---|---|---|---|
| 1. Business case | Projecteigenaar | probleem, scope, investment, benefits, evidence | **G1** completeness; agent checkt ontbrekende benefit evidence (Distribution centre automation screenshot blocker) |
| 2. Value & capacity | FP&A | NPV/IRR/payback waar definities en cashflows bestaan, staffing/capacity impact | **G2** calculation gate; agent controleert methodiek/sensitivity/source |
| 3. Risk & alternatives | Projectmanager + FP&A | capex timing, downside, resource options, constraints | **G3** risk review + agent check van cash/feasibility |
| 4. Head stage-gate approval | **FP&A Head** als module-business final approver | stage gate besluit; **waar formeel investeringscomité/corporate policy bestaat blijft diens verplichte signoff aanvullend** | **G4** Head decision + agent last review; wettelijke/comité-harde gate niet overrulbaar |
| 5. Track benefits | Projecteigenaar | actual vs business case, delivery benefits en opvolging | **G5** benefit validation/closure + agent review, preserve original assumption |

**Output:** investment decision, risk evidence, benefits tracking; blocked blijven wanneer bewijs ontbreekt.

### W06 · PERSONEELSPLAN (4 stappen)

| Stap | Owner | Werk | Gate + agent-final-review |
|---|---|---|---|
| 1. Reconcile positions | HR | approved workforce current positions, open posts, salaries within HR scope | **G1** data/HR check, agent checkt FTE consistency en privacygrenzen |
| 2. Plan cost & staffing | FP&A + HR | hires, attrition, compensation, scenario opties, cost/cash forecasts | **G2** financial calculation + agent check over wage formulas en timing |
| 3. Head approval | **FP&A Head** (business budget), HR toestemming waar vereist | approved staffing proposal, budget effect, position owner | **G3** Head decision + agent review, HR restricted facts niet ongeautoriseerd vrijgeven |
| 4. HR handover | HR | approved positions transferred to authorised HR process, status & reconciliation | **G4** fulfillment/ack + agent review of intended positions vs handover |

**Output:** approved staffing/FTE financial plan, plus bevoegde HR-acties; geen automatische personeelsaanname zonder HR-check.

### W07 · PEER BENCHMARKING REVIEW (4 stappen; optioneel template)

| Stap | Owner | Werk | Gate + agent-final-review |
|---|---|---|---|
| 1. Select peer universe | Strategy / FP&A | target, sector/subsector, geography, scale, candidate and excluded peers with reasons | **G1** peer eligibility check + agent review van vergelijkbaarheid en coverage |
| 2. Ingest annual reports | Data steward / source adapter | SEC/ESEF/Companies House or authorised issuer filings, doc versions, rights | **G2** source completeness and rights + agent review van ontbrekende/ongeoorloofde bron |
| 3. Normalize & validate KPIs | Peer analyst + reviewer | XBRL fact mapping, formula, currency/scale, period/accounting norm, source evidence | **G3** reviewed facts + agent consistency/citation/conflict check |
| 4. Head approve & publish | **FP&A Head** | approved peer basket + definitions + frozen benchmark snapshot | **G4** Head decision + agent final review, export/source rights/hashes/metric parity verify |

**Output:** formeel gereviewde peercomparison; gewone verkenning van peer dashboard vereist niet telkens apart W07-workspace. Bij nieuwe amended filing krijgt snapshot stale-review status, oudere snapshot blijft reproduceerbaar.

## F4. Geen geforceerde gates per klik

Een **stap** is een zakelijke fase met taken; een **gate** is een controleerbaar beslismoment. Veel stappen hebben in bovenstaande templates één gate, maar Admin kan voor een eenvoudige interne taak een stap zonder formele gate configureren, en voor materiële beslissingen meerdere harde gatechecks toepassen. **De nieuwe eis geldt voor iedere geconfigureerde gate, ongeacht aantal stappen:** onmiddellijk na de menselijke gatebeslissing en vóór effectieve overgang voert de agent een laatste onafhankelijke review uit. Een normale taakvoltooiing zonder gate vraagt geen dure volledige agentrun. Alle gates in voorgestelde defaulttemplates hierboven zijn benoemd als G1–Gx.

---

# G. NIEUW — POST-GATE FINAL AGENT REVIEW

## G1. Bedoelde semantiek

**Per geconfigureerde gate** volgt op het menselijke besluit een verplichte onafhankelijke agentcontrole van de **exacte ingediende en goedgekeurde snapshot**. De agent is niet zelf de approver; hij is een verificatielaag die de overgang finaliseert, advisory findings kan vastleggen of blocking inconsistencies kan escaleren. De FP&A Head mag zakelijke bezwaren overrulen, maar geen niet-onderhandelbare security/data-integriteits/policy-gates.

```mermaid
flowchart TD
    A[Step work complete; immutable candidate version] --> B[Automated deterministic pre-gate checks]
    B -->|hard failure| R[Blocked / fix data]
    B -->|pass| C[Human gate decision]
    C -->|reject / rework| Q[New draft / corrections]
    C -->|approve / Head override| D[POST-GATE AGENT FINAL REVIEW]
    D --> E{Verification result}
    E -->|PASS| F[Gate finalised; advance]
    E -->|ADVISORY| H[Logged finding; Head accepts or reworks]
    H -->|Approved advisory override| F
    H -->|Rework| Q
    E -->|BLOCKER| I[Pause gate; owner notified; hard checks re-run]
    I --> Q
    I -->|Eligible non-hard finding; Head override with reason| J[Reviewed override + independent deterministic checks]
    J --> F
    F --> K[Next step / publication / monitoring]
```

**N.B.** Een agentcontrole is niet hetzelfde als het model dat aan zichzelf vraagt of zijn antwoord klopt: financiële berekeningen en formele checks moeten server-side deterministisch en onafhankelijk van LLM-instructies worden uitgevoerd. De agent mag die resultaten interpreteren, evidence samenstellen en onverklaarde afwijkingen signaleren. De gate kan niet passeren alleen doordat de agent `PASS` schrijft; de policy engine valideert verplichte objecten, resultaten en checks.

## G2. Exacte server-side state machine

`draft → submitted → deterministic_checks_passed → awaiting_human_gate → human_approved_pending_agent_review → final_review_running → {passed, advisory_pending, blocking_failure} → {gate_completed, overridden_advisory, rework_required}`.

- `approved_pending_agent` is **geen** definitief gepubliceerde goedkeuring. UI toont `Approved by Head · AI last review pending` totdat gate compleet.
- Een agentresultaat moet bij exact dezelfde `candidate_hash`, `decision_id`, `source_vintage`, `policy_version` en `review_prompt_version` horen. Bij wijziging is resultaat `stale` en wordt nieuwe check verplicht.
- Retries gebruiken idempotency key `workspace_id:gate_id:decision_version:review_policy_version`; geen dubbele taken/events/approval.
- `blocked` betekent dat de gate niet stilzwijgend doorgaat. `advisory` vraagt expliciete Head-acceptatie of doorverwijzing; configureer geen default auto-accept.
- `timeout/error` wordt `review_unavailable` → gate wacht/wordt geretryd; mag niet als PASS worden geïnterpreteerd.
- Head kan ook na succesvolle agentreview de gate heropenen; dat maakt een nieuwe draft met referentie naar vorige versie. De oude audit blijft onveranderd.
- Bij `Publish` gate: backend vergelijkt gepubliceerd artifact-hash en financiële totalen met approved snapshot én registreert externe ontvangst waar van toepassing; een postgate flag kan release annuleren of als incident escaleren als iets al extern is verspreid (niet doen alsof externe verzending terug te draaien is).

## G3. Agent Review Checklist per gate

1. **Identity/scope:** tenant, entiteit, boekperiode, projecttype, actor en toegewezen rol kloppen.
2. **Exact-version binding:** input snapshot, modelversion, assumption hashes, baseline en source vintages overeenkomen met het geaccordeerde dossier.
3. **Financial correctness:** reconciliatie bewijs voor P&L/BS/CF, budget-/transfer-totalen, FTE-rollforward, PR/PO-matches, peer-numerator/denominator volgens gate-type.
4. **Completeness:** verplichte inputs, taken, eigenaar, redenen, bronnen, datacoverage en vereiste commentaren aanwezig.
5. **Material exceptions:** open blokkades, unresolved variances, scenario cashfloor, capacity, missing benefits, out-of-policy override.
6. **Evidence and claims:** AI-claims zijn onderbouwd; bronverwijzingen/filing tag, confidence en herkomst; geen toekomstige informatie in historische backtest.
7. **Policy/permissions:** modellen/brondata gescoord volgens geldende policy, reviewrechten en segregation; agent kan geen ontbrekende approval namens medewerker invullen.
8. **Next-step readiness:** next owner en due date bekend, leverbare artifact refs aanwezig, geen stale dependent review.
9. **Action follow-up:** compacte samenvatting, recommendation, severity en eventuele rework task met eigenaar/deadline.
10. **Trace and reproducibility:** reproduceerbare run ID, source snapshot hash, toolcalls, criteria-versie, timing/cost en agentresultaat geregistreerd.

**Reviewoutput:**

```json
{
  "review_id": "example-review-id",
  "workspace_id": "example-workspace-id",
  "gate_id": "G3",
  "decision_id": "example-decision-id",
  "decision_version_hash": "example-content-hash",
  "agent_policy_version": "fpa-postgate-v1",
  "status": "PASS|ADVISORY|BLOCKER|UNAVAILABLE",
  "deterministic_controls": [{"control_id": "bs_balance", "status": "PASS|FAIL|NOT_APPLICABLE", "evidence_ref": "..."}],
  "findings": [{"severity": "advisory", "claim": "...", "evidence_refs": ["..."], "recommended_owner_role": "FP&A"}],
  "next_gate_allowed": false,
  "reviewed_at": "<server-generated-timestamp>",
  "model_trace_ref": "..."
}
```

`next_gate_allowed` wordt **uitsluitend door de policy/verificatieservice berekend**, nooit uit vrije LLM-tekst vertrouwd. De agent levert gestructureerde findings; de backend finaliseert.

## G4. Agent last review UX — minimaal maar zichtbaar

- Projectkaart: bij gate een kleine check / amber finding / rood blocker. Geen grote AI-panel bij alle kaarten.
- Workspace: na Head/owner beslissing verschijnt onder `Current step` compacte regel `Final agent review · Running`, daarna `Passed` / `1 advisory` / `Blocked`; klik opent `Agent Final Review` drawer.
- Drawer: `Version reviewed`, `What was checked`, `Findings`, `Evidence`, `Next action`, `Agent run details`. Maximum 3 belangrijkste bevindingen eerst; `Show all evidence` voor de rest.
- FP&A Head queue: aparte filter `Post-gate findings`, `Override advisory`, `Needs rework`. Knoppen `Accept findings`, `Request changes`, `Override advisory` zichtbaar op bevoegdheidscontrole.
- Work: een blocking finding maakt een taak met bronreferentie, verantwoordelijke en vervaldatum. Agent kan concept resolution presenteren, niet het besluit automatisch uitvoeren.

## G5. Tests voor gate-review

- Een approval zonder postgate `PASS`/getekende advisory override wordt niet gepubliceerd.
- Agent kan `PASS` hallucineren: deterministic check `FAIL` houdt gate geblokkeerd.
- Model/gegevens veranderen tussen besluit en review: stale result → herbeoordeling.
- Worker crash/retry creëert één review per version+policy en geen dubbele release.
- Dezelfde review mag niet onbedoeld verschillende tenantversies benaderen.
- Head business advisory override vereist actor, reden, exact findings, time en audit; hard control blijft blokkeren.
- Zelfs wanneer er geen open findings zijn, registreert de agent review exacte versie, bewijs, verdict en runtime.

---

# H. FP&A HEAD EN OVERIGE ROLLEN

## H1. Definitieve bevoegdheden

| Rol | Standaard workspace/dashboards | Acties |
|---|---|---|
| **FP&A Head (module-superapprover)** | volledige toegestane groeps-Cockpit, Planning, Control, Variance, Peers, alle moduleprojecten en besluitqueue | Kan *alle zakelijke FP&A-workspacegates* goedkeuren, afwijzen, terugsturen, heropenen en gemotiveerd overrulen; kan review/delegatie aanpassen, geconsolideerde versies accorderen en publiceren via aangewezen publisher-route |
| CFO / executive | Cockpit, Planning summary, Peer, toegewezen projects | Groepsinzicht en eventueel beleidsgestuurde mede-signoff; geen impliciete override op Head's modulebeheer tenzij afzonderlijk grant |
| FP&A analyst/lead | Planning en toegewezen projecten | Drafts, analyses, scenario's, verklaringen, voorstellen, submit; niet zelfstandig een laatste Head-gate omzeilen |
| Controller | Budget Control, Actuals & Variance, Budgetbeheer/Maandrapportage | Exceptions/reconciliation, transfers beoordelen, bewijs en financiële correctieverzoeken |
| Budgethouder / BU Finance | eigen budget, commitments, varianties, assigned tasks | scoped input, commentaar, transfer request, eigen document en submission |
| Data steward | Intake/Quality/close | data mappings/ingest completeness, stempel van bronrecords; geen financiële business approval |
| HR | Workforce en Personeelsplan | position/compensation binnen HR-grant, HR-compliance signoff waar verplicht |
| Treasury | Forecast/Drivers cash, Scenarios | cashfloor, financing/FX/working capital assumptions, treasury validation |
| Strategy / peer analyst | Peer dashboard en reviewworkspace | peer eligibility, facts, normalization requests, recommendations |
| Projecteigenaar/Manager | investeringsproject | business case, benefit evidence, delivery tasks |
| Auditor / Compliance | scoped read-only evidence | inspecteren, exporteren conform policy, geen wijziging |
| Admin | bestaande Admin-console | technische module- en gebruikersconfig, tools/skills/prompts/connectors; niet automatisch business approval |
| Finance Agent / Review Agent | via bestaande Sidekick/Tasks | read, analyze, propose, final-review findings; nooit formeel namens mens approve/publish/transfer uitvoeren |

## H2. Wat 'alles overrullen en approven' betekent

**MUST:** FP&A Head heeft binnen zijn tenant en geautoriseerde financiële scope een **universele business-workflowgrant** `fpa:gate:approve:any` + `fpa:gate:override:business` + `fpa:gate:reopen:any` + `fpa:release:authorize`. Is dus niet gebonden aan elke afzonderlijke project-eigenaar, ook niet aan oorspronkelijke budgethouder/forecast reviewer. De UI toont `Override` bij zakelijke gates, inclusief reeds `approved` beslissingen die binnen een geconfigureerde reopen policy vallen.

**MUST NOT:** die grant omzeilt GEEN `tenant_id`, data classification, PII/HR privacy, verplichte wettelijk gescheiden rollen, harde finance integrity invariants, security/SSO, ongeldige FX/units/period, of werkelijk door derden te accorderen bank/ERP-acties. Speciale modelpromotievalidatie uit bestaande Predictive Governance blijft van kracht, tenzij organisatiebeleid Head *separaat* een geldige approverrol geeft en SoD niet schendt. Investeringscomité blijft vereist als corporate policy dat vereist.

**Override flow:** Head selecteert doelgate en exact current-version hash → krijgt oude beslissing, agent findings en hard checks → kiest `Approve`, `Reject`, `Send back`, `Override business/advisory`, `Reopen` → vult reden (minimaal verklarende tekst), mogelijk referentie/evidence en effectiviteit in → backend autoriseert scope/policy → nieuwe `Decision`/`Override` append-only → verplichte **postgate agent final review** op die versie → audit/notificatie. Eerdere decisions worden nooit destructief overschreven.

**Conflict/SoD:** voor niet-delegeerbare hard-gates kan de Head niet zowel modeldeveloper/validator/approver zijn wanneer gespecialiseerde governance dat uitsluit. `override_business` kan geen `hard_validation_fail` overrulen. Head ziet de afwijzingsreden en kan een gecontroleerde herstelroute starten.

## H3. Resource-autorisation

Beveilig op server, query, cache, widgets, agentcontext, exports en documenten volgens `tenant → module enabled → role → entity/BU/cost center/project → period/version → action → data classification`. Geen publiek `all` wanneer rolmapping ontbreekt; een ontbrekende scope is **deny**, niet privilege. Dashboards/Overview filteren alleen opties waarvoor ook de backend cijfers mag vrijgeven. Audit Head override en verboden cross-tenant-pogingen. Een Admin zonder `fpa:gate:*` krijgt geen financiële business approval.


# I. NEW WORKSPACE WIZARD — ADAPTIEF EN ONTOLOGY-AWARE

## I1. Entry en gebruikerservaring

Vanuit `Projects → + New project`, `Workflows → Create workspace` of contextueel vanuit een dashboard (`Start Forecastcyclus`, `Request Budget transfer`, `Create peer review`). Open één full-height modal/side-sheet boven dezelfde Frontier-werkruimte: **geen aparte wizard-app**. Bovenaan titel `Create workspace` met vijf rustige voortgangsegmenten; `Back`, `Continue`, `Cancel` en definitief `Create workspace`. Bij annuleren kan een draft worden behouden als de gebruiker daarom vraagt; **geen definitieve workspace vóór bevestiging**.

**Wizard heeft standaard vijf invoerstappen**, maar de aangemaakte workspace heeft het variabele aantal stappen uit template. De wizard mag per type een sectie overslaan of bijvoegen (bijv. peer KPIs, investeringscase), mits headerprogress correct blijft. AI mag voorbereiden maar nooit automatisch indienen of roltoegang verhogen.

### Wizard Stap 1 — Choose workspace type

- Kaarten voor 6 vaste templates en optionele `Peer Benchmarking Review` indien feature actief; korte omschrijving, owner, aantal workflowstappen (4/5/6), output en typische benodigde data.
- Templates moeten in Admin configureerbaar en versioned zijn; alleen toegestane modules/templates zichtbaar.
- `Start from related record` preselecteert type op basis van deep-link, toont welke record/baseline context uit dashboard is ontvangen.
- Optioneel workspace naam, beschrijving, business question/goal, priority; geen verzonnen projecttemplate als niet geregistreerd.

### Wizard Stap 2 — Financial scope, time period & versions

- **Tenant/company**, legal entity / consolidated group, BU, cost center, project(s) of workstream; autorisatielijst server-side.
- **Period:** boekjaar, begin- en eindperiode, actuals cutoff, close calendar, forecast horizon (rolling 12 months waar relevant), reporting/peer year, scenario effective date, project plan horizon; kalender- en tijdzonevalidator.
- **Reference versions:** approved budget, forecast run, scenario baseline, prior month close, peer set/sources where appropriate. Toon `source data available to...` en flags.
- **Currency, scale, accounting policy** uit geconfigureerde settings, niet vrij gokken.
- **Data readiness widget:** groen/geldig, missing mappings, stale connector, incomplete snapshot, unauthorised source. Ontbrekende vereiste data blokkeert correcte creatie of laat een expliciet `Needs setup` draft als workflowbeleid dit toestaat.

### Wizard Stap 3 — Define steps, tasks & people (AI suggests)

- Render **aantal/volgorde uit gekozen workflowtemplate**, inclusief gates. Per stap: naam, owner role, verantwoordelijke persoon/team, contributor(s), reviewer/gate approver, vereiste taken, input artifacts, evidence, hard checks, agent postgate review (on/off *alleen waar policy gate uitschakelen toestaat*, default verplicht).
- AI **mag** op basis van ontology/Company Brain/owner-metadata, eerdere goedgekeurde workspaces, personeelsrollen, active entity structure en taakafhankelijkheden een `Suggested task plan` voorstellen. Laat bij elk voorstel **why suggested, evidence links, last verified and permission checks** zien.
- Suggestiepersonen alleen uit echte tenancy/org-person records en hun toegestane rolscopes. Als geen eigenaar bekend: `Unassigned—select responsible person`; **geen fictieve namen**. Zichtbare eigenaar heeft een editable select/lookup. FP&A Head wordt standaard als laatste module-business approver ingesteld; als gebruiker andere gate approver kiest, Head override-grant blijft van kracht.
- Templategebaseerde taken eerst deterministisch, AI mag aanvullende taken/competenties/risico's voorstellen; gebruiker kan suggesties accepteren, wijzigen of weigeren. Laat geen handeling `AI assigned` zonder expliciete acceptatie.
- Houd `Task owner` apart van `Gate approver` en `AI reviewer`; reviewagent is geen menselijke medewerker en krijgt beperkte read-only capabilities.
- Als gebruiker rollen wijzigt, hercontroleer SoD, policy en access. Toon hard conflict (geen enkel bevoegd reviewer) vs advisory (onvoldoende capaciteit).

### Wizard Stap 4 — Deadlines, dependencies & escalation

- Gebruiker kiest target end date en eventueel per gate datum/tijd. Toon voorgestelde step deadlines in een compacte timeline.
- Datums worden berekend uit **echte** fiscal/close calendar, weekends/feestdagen volgens ingestelde kalender, taakafhankelijkheden, SLA's, bestaande workloads/availability indien dat gekoppeld is, en explicit buffers voor human gate + agent final review.
- AI-suggesties altijd gelabeld `Suggested` en brongebaseerd. Geen claim dat iemands agenda beschikbaar is als calendar connector niet bestaat; dan alleen template-SLA of handmatige planning.
- Validaties: deadline niet vóór upstream gate, geen backdating op immutable close zonder restatement, geen approval met ontbrekende persoon. De gebruiker kan deadlines override **als policy toestaat**; reden bij materiële afwijking.
- Reminders/escalaties naar Task/Automation: `due_soon`, `overdue`, `blocker`, `awaiting_Head`, `postgate_review_unavailable`; dedup/cooldown en juiste owner. Geen automatisch versturen van externe mails zonder tool + expliciete gebruikerstoestemming.

### Wizard Stap 5 — Review & create

- Samenvatting: template & version, naam/goal, tenant/entity, period, baseline, currency, sources/quality, alle stappen en gates, owner/team/approver, user-accepted AI-suggesties, deadlines, privacy/permissions, risks.
- Statusreview: `Ready to create` of exact lijst blockers. `Create workspace` schrijft in **één consistente operatie** workspace, version references, step instances, gates, task allocations, comments, deadline policy, accepted suggestion evidence, activity event. Bij fout rollback, geen halfgemaakte workspace.
- Na creatie open Workspace Detail op `Step 1` met status `active` of policy-allowed `needs_setup`. Houd wizard configuratiesnapshot en provenance in audit.

## I2. Concrete wizard datastructuur (conceptueel)

```json
{
  "template_id": "forecast_cycle",
  "template_version": "1.0.0",
  "name": "Q4 rolling forecast",
  "company_id": "<authorized-company>",
  "entity_scope": ["<authorized-entity>"],
  "fiscal_year": 2027,
  "period_start": "2027-01",
  "period_end": "2027-12",
  "actuals_cutoff": "<closed-period-or-null>",
  "reference_snapshot_ids": ["<approved-version-id>"],
  "steps": [
    {"step_key": "fix_cutoff", "owner_user_id": "<real-directory-user>", "gate_key": "G1", "due_at": "<validated-date>"}
  ],
  "ai_suggestions": [{"suggestion_id": "...", "basis_refs": ["..."], "accepted": true, "modified_by": "..."}],
  "target_end_at": "<validated-date>",
  "reason": "<user-entered-business-context>"
}
```

Alle IDs en dates in angle brackets zijn **contractplaceholders**; een echte request moet geldige IDs/references uit backend hebben.

## I3. Wizard AI + ontology pipeline

`Template selected → Resolve authorized ontology entities → Match people/ownership/role grants → Identify needed source objects and dataset quality → Generate deterministic default step/task list → Optional agent proposes gaps/extra tasks and deadlines → Validate suggestions against allowed user IDs, time/calendar/SoD → Show evidence/rationale → User edits/accepts → Server validation → Atomic create`.

**Ontwerpregel:** ontology kan relaties en voorgestelde eigenaren leveren, maar geen feitelijke approvalbevoegdheid creëren. Agent mag een naam suggereren alleen wanneer de Identity/People API die persoon en scope teruggeeft; anders role placeholder.

## I4. Wizard acceptatie

- Alle zeven types tonen juiste stapcount, W07 alleen bij peer feature flag.
- Fiscal year, legal entity en actuals cutoff zijn verplicht indien template nodig; invalide scope blokkeert create.
- Geen fictieve `AI suggested owner`; elke voorgestelde persoon verwijst naar geldige directory-record en heeft explainable evidence.
- Veranderen van owner maakt alle downstream suggesties opnieuw gevalideerd, niet stilzwijgend overgenomen.
- Deadline na gate kan niet vóór gate; locale/timezone/AED/EUR scales correct verwerkt.
- Bij create wordt geen dubbele workspace gemaakt na dubbelklikken/reties.
- Rolrechten en publicatiepolicy blijven van kracht na alle AI-suggesties.

---

# J. ADMIN — ALLE INSTELLINGEN EN MODULECONTROLS

## J1. Bestaande Adminroutes daadwerkelijk aansluiten

| Admin-section | FP&A gedrag | Bestaand vs uitbreiding |
|---|---|---|
| **Modules** | Enable/disable FP&A, default dashboards, start dashboard (binnen module Dashboard Overview als landing), period, per tenant data readiness | bestaande AdminModules + nieuwe typed wizard/config |
| **People / Accounts / SSO** | FP&A Head, lead, analyst, controller, budgethouder, HR, Treasury, stewardship, strategy, viewer; per BU/entity grants | platform-identity hergebruiken + nieuwe Finance RBAC/ABAC objects |
| **Dashboards & access** | Who sees Dashboard Overview en welke vier tiles/destinations; samenhang met business function en personal prefs | bestaand audience systeem + fail-closed resource scope |
| **Tools** | Toggle `fpa_analyse`, `scenario_preview`, `gate_final_review`, `peer_extract`, `peer_normalize`, `finance_pack`, `forecast_widget_publish` waar passend | shared Tool Library uitbreiden; geen autonoom financiële approval-tool |
| **Skills & Prompts** | Budget review, variance narration, bilingual pack, peer extraction, agent postgate checklist, finance explanations | bestaande approval/override/versioned promptservice |
| **AI refresh / Automation** | Periodic data freshness, forecast drift, source amendments, gate-review retries, overdue tasks | hergebruik scheduled tasks en events, geen tweede scheduler |
| **Predictions / Governance** | model registry, candidate selection, rolling backtests, validation, SHAP explanations, deployment, widget approval/publication | existing Predictive Governance, geen nieuwe MLflow |
| **Connections** | ERP/SAP/Oracle/SQL, HR/payroll, treasury, document store/SharePoint, external rates, SEC/ESEF/UK filing connectors | credentials safe server-side, adapters met capability/permissions |
| **Zones / Tags / Rules / PII / Semantic** | mappings, finance entity/KPI ontology, source-quality checks, data classification en leakage prevention | gedeelde Data Foundation |
| **Brand, Import & Export** | Frontier style, template company branding, XLSX/PPTX/Arabic pack, retention/export rights | bestaand design/export waar mogelijk |
| **Evaluation/Observability** | data tests, forecasts backtests, scenario/peer tests, agent postgate evals en logs | bestaande Tests/MLflow uitbreiden |

## J2. FP&A-specific Admin settings (typed, versioned)

Huidige Admin Modules-setting map bevat **numerieke thresholds**; daar mogen niet direct JSON-complexe governance policies worden ingefietst alsof de UI dat kan. Implementeer aparte getypeerde `FPAModuleSettings` met server schema, migraties, defaults, revisions, validated edits en audit. Subsecties:

- `General`: enabled capabilities, logo/sector template, company fiscal calendar, time zone, base currency, scales, FX translation policy, materiality.
- `Planning & Budget`: approval/workflow policy, scope, budgets, input/spreading rules, booking calendars, actuals locks, submission deadlines.
- `Forecasting`: allowed models, horizons, backtest/holdout policy, band coverage, model promotion, stale-run rules, widget placement defaults.
- `Scenarios`: allowed driver definitions/ranges, scenario names/presets, accepted distributions and correlations, sensitivity limits, simulation seeds/reproducibility, solver/time/cost budgets, permitted external shocks and source vintages.
- `Treasury & Budget Control`: minimum cash, loan facilities, debt policy, DSO/DPO/DIO, PR reserves, transfer thresholds, tolerance/approval chains.
- `Workforce`: FTE/payroll aggregate views and HR permission boundaries; headcount/benefits assumptions.
- `Workspaces & Gates`: templates, step/owner permissions, gate definitions, Head superapproval policy, post-gate agent review REQUIRED, rework and override reasons, task/calendar SLA, retention.
- `Peer Intelligence`: permitted sectors/subsectors, data sources, license/access rights, filing freshness, mapping versions, review thresholds, minimum peer-count for percentile, allowed exports.
- `AI & Data Trust`: agent permissions, mandatory citations, prompt overrides, logging minimisation, language settings, brand/export and policy evidence requirements.

**Typed sample:**

```yaml
schema_version: fpa-admin-v1
planning:
  default_horizon_months: 12
  closed_periods_immutable: true
workflow:
  require_postgate_agent_review: true
  fpa_head_business_override: true
  allow_hard_control_override: false
  require_override_reason: true
  postgate_timeout_policy: block_and_retry
peer_benchmarking:
  enabled: true
  min_valid_peers_for_percentile: 3
  allow_unreviewed_data_in_official_benchmark: false
  allow_metric_comparison_without_definition_match: false
```

Bovenstaande policywaarden zijn **voorgestelde defaults**. Geen hardcoded nieuwe customer fact, en config kan niet buiten security policy treden. `min_valid_peers_for_percentile=3` is productminimum voor beperkte demonstratie; label small sample, niet alsof kwartielen statistisch robuust zijn. Voor formele peer reporting kan een hogere minimumwaarde worden geconfigureerd.

## J3. Bijzondere Admin-controles

- Module disabled → route/app/API/widget/agent read/exports voor tenant geblokkeerd. Tenant B unaffected.
- Workflow template upgrade: bestaande workspaces houden hun `template_version`; migratie alleen geautoriseerd en controleerbaar.
- Wijziging `gate_final_review` prompt/policy: nieuwe reviews krijgen nieuwe versie; oude reviews behouden oorspronkelijke referentie.
- Finance Head override grants alleen door bevoegde identity admin en binnen tenant; geen self-assign via User Preference.
- Publisher kan snapshot niet uitwisselen nadat Head versie heeft geaccordeerd; reapproval vereist.
- Peer source terms/limits worden geconfigureerd per provider en meegedragen naar export/reuse policy.

---

# K. PEER BENCHMARKING — JAARVERSLAGEN EN SECTOR-KPI'S

## K1. Productdoel en juiste granulariteit

Vergelijk eigen onderneming met **vergelijkbare werkelijk rapporterende ondernemingen**, op financial en sector KPI's uit officiële public filings/jaarverslagen. Niet elke onderneming heeft een legitieme vergelijkingsbasis. Gebruiker ziet businessmodel, geografie, omvang, segmentmix, reporting basis, year-end, currency and scope differences. Deze worden meegenomen in eligibility/review en bij KPI in Methodology.

**Eerste bronprioriteit:** (1) SEC EDGAR filings / companyfacts/XBRL voor VS (officieel en relatief gestructureerd); (2) ESEF/XHTML Inline XBRL waar officiële EU-publicatie beschikbaar is; (3) UK Companies House als de feitelijke filing toegankelijk/adequaat is; (4) official Investor Relations/regulator/beursjaarverslagen MENA en client uploads met expliciet toegestaan gebruik. Niets claimen over een uniforme publieke Gulf/MENA API.

## K2. Peer ingestion en normalisatie

1. Selecteer sector/subsector en target company, peer candidates met source/eligibility.
2. Reviewer beoordeelt peers: businessmodel, region, size, integration, metric disclosure, consolidated/single entity, IFRS/US GAAP, FY end, lease policy.
3. Vind officiële filing en **vintage**, documentID, period end, publicatiedatum, URL, hash, bronrechten.
4. Parse **XBRL eerst** (EdgarTools/Arelle waar beschikbaar); PDF fallback via Docling/doc processor bij toegestane bron; tabel-/tekstbron met pagina/sectie ref.
5. Leg ruwe facts op exact niveau vast: `concept`, `context`, `period`, `unit`, `scale`, `consolidation`, `sign`, `reportedCurrency`, `filingVersion`; behoud origineel, geen permanente overwrite.
6. Map naar canonical KPI concepten met definitieversie en semantische controlevragen; teken afwijkende IFRS/GAAP/EBITDA/leases/adjustment policy.
7. Normaliseer vergelijkbare perioden/currency/scale waar methodologisch gerechtvaardigd en data bestaat; documenteer rates/dates en onderscheid reported van adjusted.
8. Bereken ratio's deterministisch. Bij missende teller/noemer `N/A`, niet 0. Bij onvoldoende comparable peers geen percentiel.
9. Human reviewer bevestigt fact, scope, provenance, formula, exclusion, permissions; AI-extracties nooit automatisch gecertificeerd.
10. Version peer basket + KPI snapshot en publiceer; bij amended filings nieuwe source vintage en old snapshot reproduceerbaar, dependent analyses `stale`.

**Bronbewijs in UI:** filing URL, datum, issuer, ID, pagina/table of XBRL tag/context, exact reported value/unit, normalized value met rule, confidence, reviewer, audit, allowable export/reuse. Geen gemodificeerde PDF heruitgeven zonder rechten.

## K3. Financiële kern-KPI-definities (configureerbare formele definities)

| KPI | Basisformule (te versioneren) | Controle |
|---|---|---|
| Revenue growth % | `(Revenue_t / Revenue_t-1) - 1` | scope, discontinued operations, FX, FY comparability |
| Operating margin | `Operating income / Revenue` | definite operating profit, uitzonderlijke kosten |
| EBITDA margin | `Comparable EBITDA / Revenue` | EBITDA is vaak non-GAAP, reported/adjusted separaat |
| ROCE | `EBIT / Average capital employed` | consistent capital employed, lease/debt policy |
| CapEx intensity | `Comparable capital expenditure / Revenue` | cash vs additions/acquired assets |
| CFO conversion | `Operating cash flow / Comparable EBITDA` | belastingen, WC, category definitions |
| Net Debt / EBITDA | `(Borrowings - eligible cash) / Comparable EBITDA` | leases/restricted cash, sign, zero denominator |
| DSO | `Average AR / credit sales × days` | credit sales data of N/A, period |
| DPO | `Average AP / relevant purchases or COGS × days` | policy kiezen en consistent toepassen |
| DIO | `Average inventory / COGS × days` | balance averages, excluded inventory classes |

## K4. Sectorspecifieke KPI catalogus (waar disclosures werkelijk bestaan)

**Oil & Gas — Upstream:** production (boe/day), realized price by oil/gas/NGL, lifting cost per boe, production cost/boe, reserves-to-production, reserves replacement, development/maintenance capex, reinvestment ratio, debt/cash. Let op boe-conversies, ownership/net entitlement, reserves-classification, FX, transport/tax inclusions, integrated vs upstream subsectors. Geen gemengde peerpercentielen als upstream en petrochemical segments financieel niet te scheiden zijn.

**Distribution / Logistics:** gross margin, revenue/FTE, inventory turnover, DSO/DPO/DIO, warehouse/logistics expense % of sales, transport cost per delivered unit waar disclosure bestaat, operating cash conversion. Fulfilment/OTIF of same-store sales alleen bij expliciete metriekdefinities; anders N/A.

**Retail:** comparable store growth, gross margin, inventory turnover, revenue/store, revenue/m² indien consistent. **Banking** (latere sectorsjabloon): cost-income, CET1, NPL, provision coverage, ROE; niet banks met industrie-EBITDA vergelijken. **Utilities/Insurance/Healthcare** later via aparte reviewed catalogus.

## K5. Peer selection & visualisaties

- Peer filterkaart rechtsboven: `peer basket`, `sector`, `geography`, `FY`, `currency`, `reviewed only`, `comparison method`, `n`.
- Voorbeeld chart: **Eigen bedrijf** als diamond/line, `peer median`, P25/P75 of min–max als en slechts als voldoende gevalideerde peers, data count, optional rank; geen verborgen outliers.
- Kleine KPI-tiles met `delta to peer median`, bronjaar, methodologisch warning icon; `Evidence` opent fact. Tooltip `Rank based on n compatible peers`.
- Jaartrends 3–5 FY alleen als voor iedere periode expliciet vergelijkbare data bestaan; restatements per vintage.
- AI insight mag mogelijke driver/case aanwijzen maar mag geen ongeverifieerde oorzaak of fictieve norm stellen. `Open in Scenarios` is altijd een gecontroleerd *what-if-voorstel*, nooit dataoverneming.

## K6. Source/data permission policies

SEC fair access: respecteer huidige SEC-richtlijn van **maximaal 10 requests/sec per gebruiker** plus identificerende User-Agent, caching, retry/backoff, geen onbeperkte crawler. Andere bronportals hebben eigen quota en opslag-/hergebruiksvoorwaarden. Softwarelicentie (MIT/Apache) geeft geen rechten op onderliggende data; ook geparste modelgewichten en documentredistributie apart evalueren. Bronlocatie en data permission-config worden per tenant en per document vastgelegd, en meegegeven naar export.

---


# L. FINANCIËLE ENGINES, REKENLOGICA EN TECHNISCHE INTEGRATIE

## L1. Systeemarchitectuur: module als consument/orkestrator van gedeelde engines

```mermaid
flowchart TB
  UI["Existing Frontier UI: Dashboard Overview / Planning / Control / Actuals / Peers / Projects / Work"]
  AG["Personal AI Sidekick + Postgate Review Agent"]
  ADMIN["Existing Admin: modules / people / roles / policies / data / models"]
  GW["Governed Capability Gateway: tenancy + RBAC + resource ACL + versions"]
  MOD["Budgeting & FP&A module adapter / typed domain commands"]
  ONT["Shared ontology / semantic KPI / document provenance"]
  PLAN["Shared financial planning calculation engine (M02/M12)"]
  PRED["Existing Predictive Intelligence (M04): approved forecast runs"]
  SIM["Scenario Engine (M05) + sensitivity / Monte Carlo adapters"]
  OPT["Decision Optimization adapter (optional)"]
  BI["BI & Digital Diagnostics: actuals / variance / root-cause"]
  PEER["Peer Benchmarking: filings / XBRL / PDF / normalization"]
  WF["Governed workspaces / gates / human decisions / agent postgate"]
  DATA["Canonical finance objects / snapshots / data products"]
  EVID["Evidence, audit, model & source versions, MLflow/tracing"]

  UI --> GW
  AG --> GW
  ADMIN --> GW
  GW --> MOD
  MOD --> ONT
  MOD --> DATA
  MOD --> PLAN
  MOD --> PRED
  MOD --> SIM
  MOD --> BI
  MOD --> PEER
  MOD --> WF
  SIM --> PLAN
  SIM -.-> PRED
  SIM -.-> OPT
  PLAN --> EVID
  PRED --> EVID
  SIM --> EVID
  PEER --> EVID
  WF --> EVID
  EVID --> UI
```

**Engine ownership:** predictive service voorspelt; scenario engine varieert de aannames en rekent what-if door; planning calculation engine bewaakt financiële statements; optimizer zoekt feasible alternatieven; BI/Diagnostics verklaart geobserveerde verschillen; peeradapter leest extern gerapporteerde feiten; Sidekick verzamelt, orkestreert en presenteert. **Een LLM is nooit het financiële rekenwerk of de policy gate.**

## L2. Scenario Engine — herstel oorspronkelijke 4 capabilities, volledige diepte

| Capability | Features | Benodigde implementatie/uitvoer |
|---|---|---|
| **C01 Scenario Setup & Assumptions** | `Scenario branching`, baseline & version, driver registry, linked exposures, external driver vintages, assumption templates | scenario branches als immutable deltas, owner, version hash; fixed historical cutoff; materiality en scope |
| **C02 Sensitivities & Simulation** | One-way/two-way, deterministic stress, Monte Carlo, approved correlations/distributions | result grid, tornado, heatmap, distribution P5/P50/P95 *alleen bij echte simulatie*, seed, iterations, convergence |
| **C03 Integrated Financial Impact** | Dependency DAG, P&L/BS/CF impact, working capital, cash/facility, impact bridges | periode/entity-grain outputs, reconcile, explanation path, cash floor breach evidence |
| **C04 Constraints & Decision Review** | Liquidity/capacity/budget/contract tests, scenario rank and feasibility, optimization, decision tracking | feasible/infeasible, alternatives with objective and tradeoffs, approved decision/outcome tracking |

**M05 tien expliciete behavior requirements uit Frontier repo, niet wegredigeren:**

1. `M05-F01 Scenario branching`: baseline immutable, changed branch doesn't overwrite approved base.
2. `M05-F02 One-/two-way sensitivity`: exact deterministic functions/reproducible grid.
3. `M05-F03 Monte Carlo`: seed, distributions, correlation and convergence; repeatable at tolerance.
4. `M05-F04 Constraint optimization`: objective, variables, LP/MILP/convex capability where valid; no hidden relaxation.
5. `M05-F05 External driver binding`: exposures and lag/transforms explicit.
6. `M05-F06 Global/news risk scenarios`: dated article/external evidence linked to *hypothetical* shock; not proof of future revenue loss.
7. `M05-F07 Deep investigation trees`: hypotheses, counterevidence, unresolved questions; invalidated source causes stale conclusion.
8. `M05-F08 Scenario comparison/ranking`: profit, cash, risk, feasibility and nonfinancial tradeoffs; infeasible highlighted.
9. `M05-F09 Trigger thresholds/hysteresis`: materiality, cooldown, owner, dedup against alert storms.
10. `M05-F10 Decision and outcome learning`: chosen alternative and expected outcomes vs later actuals, preserve original known-at-time state.

**End-to-end:** `Define decision → Load authorized immutable baseline → Bind assumption/exposure/lag → Validate bounds & source availability → Compile affected DAG partitions → Recalculate integrated statements → Optional sensitivity/Monte Carlo → Constraints and optimization → Side-by-side compare → Governed workspace decision → Postgate final agent review → Publish/monitor`.

**Scenario version rules:** `scenario_id`, `base_snapshot_hash`, `branch_id`, `delta_id(s)`, `data/source_vintage`, `policy/engine version`, `scope`, `run seed`, `simulation result hash`, `review/decision`. Shared baseline via references; same 3-statement engine as Forecast, never separate UI arithmetic. Compare closed periods from same immutable actuals.

## L3. Planning calculation engine M02/M12 requirements

**Dimensional model:** sparse `tenant × legal_entity × BU × cost center × account/measure × period × version × currency`, with effective-date hierarchies. Financial measure metadata: unit, currency/scale, sign, flow vs stock, additive/semi-additive/nonadditive aggregation. Ratios like EBITDA margin worden **herberekend uit totale teller en noemer**, niet gemiddeld over units.

**Formula language:** typed, safe expressions (`+ - * /`, conditional, lookup, aggregate, lag/lead, rolling and allocation); forbidden arbitrary eval. Compile dependencies to directed acyclic graph; reject cycles with path, unknown dimensions or cross-unit/currency calculation. Recalculate affected partitions only; cache key includes tenant, formula version, baseline hash, dims, policy and source vintage. Optimistic concurrency prevents last-write-wins.

**3-statement logic per legal entity and period:**

- `Revenue = volume × price` where valid and granular enough; multiple products, returns, FX, timing and discounts separately.
- `Gross profit = revenue - COGS`; payroll/OpEx controlled by account mapping and accrual logic.
- `EBITDA`, depreciation, interest and tax follow configured accounting policies; no fixed implicit tax rate in demo unless sourced.
- `closing AR = opening AR + credit sales - collections - write-offs ± adjustments`; DSO affects collection schedule, not simply a one-line cash subtract without AR bridge.
- `closing inventory = opening + purchases/production - COGS/consumption ± adjustments` (consistent valuation); `closing AP = opening + purchases billed - payments ± adjustments`.
- `closing PPE = opening PPE + eligible CapEx additions - depreciation - disposals ± revaluations/FX`.
- `closing debt = opening debt + permitted drawdowns - repayments + other valid movements`.
- `cash before financing = opening cash + operating cashflows + investing cashflows + scheduled financing (excluding discretionary draw)`; borrow within approved facility and cashfloor policy, never invisible plug; show remaining unfunded shortfall.
- `closing cash = opening cash + net period cash movement`, including FX effects separately where relevant; `Balance sheet assets = liabilities + equity` within documented rounding tolerance.
- `budget_available = approved_budget + approved_transfers - booked_actuals - remaining_open_commitments` as governed budgeting metric; PR reserving policy and PO/invoice/actual match prevent double-counting.

**Cutoff:** historical closed months exactly accepted actuals; forward months from selected forecast/driver/model versions, no historical re-write when scenario driver changes. Financial statements over months always reconcile to previous month; no untraceable balancing plugs.

**Validation:** one unit/currency per measure cell; FX rates with effective date/source; no silent null-to-zero; sign conventions controlled; cross-entity/intercompany elimination for group view by explicit rules; expected result from independent fixture tests. Missing dimension/driver returns `unavailable` or documented fallback, not fabricated precision.

## L4. Predictive Intelligence integration

- Existing predictive service `auto_ontology/server/predict` owns training, candidate selection, modelregistry/governance, rolling-origin backtest, holdout, approval, intervals, explanation, run tracking.
- Baselines include SeasonalNaive and appropriate StatsForecast models; ML models only where history, leakage controls and comparable backtest support them.
- `WAPE = sum(abs(y-pred)) / sum(abs(y))`, bias denominator stated; evaluate same historical cutoffs and horizon for candidate/baseline. Coverage at nominal 80/95 only with measured test and sample size.
- Hierarchical reconciliation across entity/BU optional via existing algorithms or Nixtla HierarchicalForecast after test; no top-down group rollup that violates leaf total.
- Forecast official status requires existing model approval and an exact stored `ForecastRun`. Business Outlook release in Forecastcyclus separately requires Head gate + postgate review.
- SHAP/feature attribution is model interpretation, not proof of causal revenue change. Statistical models with no business drivers show time-series components with explicit label.
- Agent can recommend candidate/compare ML but cannot promote itself or fabricate model passports.

## L5. Decision Optimization and risk

Define solver contracts with `objective`, `variables`, `bounds`, `linear/nonlinear constraints`, `run_id`, `solver_version`, `time_limit`, `solution_status`, `feasibility`, `explanation`, `effective_period`, `base_ref`. First implement deterministic what-if and constraints; reuse SciPy optimization if fitting problem, use OR-Tools for justified complex combinatorial/staffing cases, not automatic dependency. `INFEASIBLE` is a valid visible result and must never silently relax cashfloor/contract/capacity constraint. Optimization proposals undergo workspace approval, not automatic ERP/HR action.

## L6. BI & Digital Diagnostics

Features: Descriptive analytics, KPI discovery/definition, rule studio with materiality/threshold, anomaly detection, root cause investigation and Monthly Business Review; apply these on FP&A actuals vs plan, PR/PO, forecast drift, workforce and peer source-quality status. A determined numerical variance is separate from AI hypothesis. Investigation path: `KPI → dimensions → contributing factors → source transactions / documents → independent computation → evidence → owner/case → reviewed explanation`; reconciliation bridge + residual = total variance.

## L7. Sidekick / agent harness integratie

Use **one visible Personal AI Sidekick** and governed capability gateway; existing LangGraph/Tasks, ontology, company brain/SOP/memory, OpenUI/popup widgets, MLflow traces and Tests. The agent can prepare tasks, propose scenarios, extract candidate peer facts, draft variance narratives, final review each gate and summarize tradeoffs. No second chat or duplicate agent platform.

Execution modes: `Direct` (safe finance query), `Workflow` (Monthly Review, workspace wizard and postgate final review), `Deep Investigation` (cross-engine diagnostics+forecast+scenario+peer). Each tool invocation gets typed input/output, scopes, timeout, idempotency, evidence and cost budgets. Restrict tools by tenant and purpose; postgate review agent **read/verify/propose** only. Avoid exposing full payroll/peer documents in model logs.

---

# M. CANONICAL DATA, DATASETS, FIXTURES EN API CONTRACTEN

## M1. Families en tabel-/objectgrain

| Familie | Objecten (conceptuele namen, bestaande tabellen eerst mappen) | Grain / keys |
|---|---|---|
| Core hierarchy | `company`, `legal_entity`, `business_unit`, `cost_center`, `project`, `account`, `budget_code`, `calendar`, `currency` | tenant + entity + effective-date hierarchy |
| ERP Actuals | `gl_entry`, `balance_snapshot`, `invoice_ar`, `invoice_ap`, `pr_line`, `po_line`, `invoice_match`, `commitment_link` | unique source row/event + period; partial matches and reversals |
| Planning | `plan_version`, `budget_line`, `forecast_snapshot`, `forecast_point`, `driver_definition`, `driver_value`, `driver_exposure`, `calculation_result` | dimension tuple + period + version + measure |
| Workforce | `headcount_snapshot`, `position`, `workforce_plan`, `salary_assumption`, `benefit_schedule`, `payroll_payment_schedule` | department/position/version/period; HR restricted detail |
| Treasury | `ar_collections`, `inventory_balance`, `ap_payments`, `cash_bridge`, `debt_facility`, `capex_schedule`, `fx_rate`, `external_series` | entity/currency/period/vintage |
| Scenario | `scenario_branch`, `scenario_delta`, `scenario_run`, `sensitivity_run`, `monte_carlo_run`, `constraint_result`, `financial_impact_point`, `decision_outcome` | baseline snapshot + branch + run + period + dimension |
| Workspaces | `workspace`, `workspace_template_version`, `step_instance`, `gate_instance`, `task_link`, `human_decision`, `override_record`, `agent_final_review`, `comment`, `attachment_ref` | tenant/workspace + exact artifact/version + actor |
| Sources | `source_system`, `ingestion_batch`, `data_quality_issue`, `source_vintage`, `document_ref`, `source_access_policy`, `evidence_ref` | source ID + timestamp/hash + tenant |
| Peer benchmark | `peer_company`, `peer_group`, `peer_group_membership`, `peer_filing`, `peer_fact`, `peer_metric_definition`, `peer_metric_mapping`, `peer_normalization`, `peer_kpi_value`, `peer_review`, `peer_snapshot` | issuer + filing + context + FY + normalized method + review version |
| Observability | `engine_run`, `verification_result`, `trace_ref`, `module_audit_event`, `export_artifact`, `plugin_license_inventory` | tenant/run/version/step/tool/actor |

**Uitwerking per tabel:** genereer migration/ERD, Pydantic API schema, unique/index/FK, ownership, classification, source and TTL. Gebruik bestaande repo-SQLAlchemy/Prisma/Postgres-achtige patronen waar van toepassing; niet automatisch aparte SQLite-vault voor businessobjecten creëren. Source granularity nooit platgooien om een mooier dashboard te maken.

## M2. Verplichte referentie- en tijdvelden

Ieder finance source or calculated artifact draagt waar relevant:

`tenant_id, legal_entity_id, business_unit_id, cost_center_id, account_id, measure_id, period_start, period_end, fiscal_calendar_id, currency, scale, value, unit, grain, sign_policy, version_id, source_system_id, source_record_id, source_vintage_id, observed_at, available_at, ingested_at, calculated_at, run_id, formula_version, model_version_id, evidence_ref, actor, status`.

Per scenario verschilt `known_at` van een toekomstige scenario effective date: externe reeks die pas na historische cutoff is gepubliceerd mag niet tijdens vroegere backtests gebruikt worden. Bitemporal/source vintage voor reissued filings. Bij HR aggregate toont frontend géén geboortedata/individuele salarisregels buiten grant.

## M3. Voorbeeld typed command contracts — definieer als capability, niet ongeteste URL claim

```yaml
# PROPOSED typed domain contracts; actual routes only after code inspection
capabilities:
  - id: fpa.workspace.create
    authority: create_governed_project
    input: CreateWorkspaceRequest
    output: WorkspaceCreatedResponse
    permission: fpa:workspace:create
    idempotency: required
    verification: schema_and_scope
  - id: fpa.forecast.get_official
    authority: read
    input: ForecastContextRequest
    output: ForecastSnapshot
    permission: fpa:forecast:read
    verification: official_run_context
  - id: fpa.scenario.preview
    authority: calculate_draft
    input: ScenarioPreviewRequest
    output: ScenarioImpactPreview
    permission: fpa:scenario:preview
    verification: financial_reconciliation
  - id: fpa.gate.decide
    authority: human_decision
    input: GateDecisionRequest
    output: GateDecisionPendingReview
    permission: fpa:gate:decide
    verification: policy_and_exact_version
  - id: fpa.gate.final_agent_review
    authority: verify_only
    input: GateReviewRequest
    output: AgentGateReviewResult
    permission: system:postgate_review
    verification: server_deterministic_policy
  - id: fpa.peer.extract
    authority: candidate_fact_proposal
    input: FilingExtractionRequest
    output: UnreviewedPeerFacts
    permission: fpa:peer:extract
    verification: source_rights_and_provenance
  - id: fpa.peer.publish_snapshot
    authority: publish_reviewed
    input: PeerPublicationRequest
    output: PublishedPeerSnapshot
    permission: fpa:peer:publish
    verification: reviewed_facts_and_gate
```

**Return contract:** error states `NOT_FOUND`, `ACCESS_DENIED`, `MISSING_INPUT`, `STALE_VERSION`, `NOT_COMPARABLE`, `HARD_CONTROL_FAILED`, `REVIEW_PENDING`, `RUN_FAILED`, `SOURCE_NOT_LICENSED`; nooit 200 met verzonnen null-as-zero. Long-running jobs volgen existing Task events/checkpoints en krijgen trace/run ID. Muterende requests vereisen expected-version/ETag en idempotency key.

## M4. Voorbeeld ScenarioPreviewRequest en result

```json
{
  "tenant_id": "<resolved-by-auth-not-client-trusted>",
  "baseline_snapshot_id": "<immutable-snapshot-id>",
  "scenario_branch_id": "<draft-id>",
  "entity_scope": ["<authorized-entity-id>"],
  "actuals_cutoff": "<validated-closed-period>",
  "horizon_months": 12,
  "deltas": [
    {"driver_id": "dso_days", "period_from": "2027-01", "new_value": 55, "unit": "days", "reason": "illustrative test"}
  ],
  "request_mode": "preview"
}
```

Server output bevat iedere financiële regel `baseline, adjusted, delta`, cashfloor/constraints, impacted dependency path, actual cutoff, result version, balance/cash recon checks, missing-data warnings en `is_official=false`. `55 days` is uitsluitend een voorbeeld van een gebruiker-gekozen what-if-waarde.

## M5. PeerKPI fact contract

```json
{
  "company_id": "<public-issuer-key>",
  "filing_id": "<source-filing-key>",
  "fiscal_year": 2025,
  "metric_id": "operating_margin",
  "scope": "consolidated",
  "period_start": "2025-01-01",
  "period_end": "2025-12-31",
  "reported_currency": "USD",
  "reported_value": null,
  "normalized_value": null,
  "unit": "ratio",
  "metric_definition_version": "metric-v1",
  "source": {"document_url": null, "xbrl_concept_or_page": null, "document_hash": null},
  "extraction_status": "awaiting_source",
  "review_status": "not_reviewed",
  "exclusion_reason": null
}
```

De nulls zijn correct tot echte facts zijn gevonden, vergeleken en gereviewd; geen demo-percentiel op basis van deze placeholders.

## M6. Demo-organisaties, data en scenario's

**Cedarline Group** (ERP/distribution/logistics, bedragen conform bestaande demo o.a. EUR thousands) en **Qarnet Energy Group** (Oil & Gas, bestaande demo o.a. AED millions) zijn twee verschillende bedrijven met eigen entiteiten, BUs, cost centers, budgethouderrollen en policy-instellingen. Vind en hergebruik bestaande fixture-/seedobjecten in `Frontier-Finance/mockup/api/mockup_api/seed*` en documenteer mappings; voeg alleen source-faithful synthetische data toe als nodig, duidelijk gelabeld.

**Verplichte datasetgroepen:** hierarchy & fiscal calendar; budget actuals (12–24 maanden of bestaande realistische fixture coverage), GL and balance, PR/PO/invoices, entity/BU budgetlines, cash/working capital & debt, Head approval actor, HR FTE/assumptions (aggregated), scenario driver values/exposures, forecast model runs/80&95 bands, project instances, gate/agent reviews, tasks, audit, external rates/vintages.  **Peer:** minimaal een reviewed demo peer set met **synthetische fictieve** peers voor UI fixtures, of een **echte openbare** SEC-reviewed beperkte set voor live demo, nooit fictieve cijfers aan echte bedrijfsetiketten hangen. Beide types afzonderlijk gelabeld en opgeslagen.

**Testgevallen:** onvolledig budgetsubmission, dubbele PO match, cashfloor breached scenario, missing benefits evidence in Distribution centre automation, model beaten baseline versus undercoverage, inconsistent HR positions, cross-tenant attempt, peer EBITDA mismatch, amended filing, agent postgate finding, Head approved advisory override, hard-check override rejected.

**Dataset generator:** deterministische seeds en stabiele IDs; fixture versie/seed, schema migration, expected reconciliations. Reproduceerbaarheid boven indrukwekkende aantallen records. De oudere `Geplakte tekst(4).txt` bevat een generator die 154 CSV-tabellen / 4.663 mockup seedrecords claimde en demo forecastwidget genereert; behandel dit als **eerdere snapshot**, hercontroleer output door uitvoering op de aangewezen repo-commit. Zo'n timeseriesfixture is niet voldoende voor volledige 3-statement/peer/gate-dataset.


# N. OPEN-SOURCE REUSE, LICENSES EN TECHNISCHE BESLISSINGEN

## N1. Repository-onderzoek en hergebruiksstrategie

**Prioriteitsregel:** Eerst check actuele aanwezige dependency, modulecode en licentie in beide Frontier repos. Pas daarna nieuwe open-source dependency. Hergebruik **functionaliteit** (parser, calculation, model, optimizer), niet complete alternatieve applicaties/UX-frameworks. Bij iedere nieuwe dependency: concrete pin (tag/SHA), `LICENSE`, `NOTICE`, third-party/model licenses, transitive dependencies, Python/Node compatibility, security advisory, SBOM, offline/repro test, provider-data terms; gebruik bij twijfel een featureflag en POC.

| Package/Repository | License van officieel project* | Frontierrepo-status op geverifieerde commit | Specifiek hergebruik | Besluit |
|---|---|---|---|---|
| [Nixtla StatsForecast](https://github.com/Nixtla/statsforecast) | Apache-2.0 | `statsforecast==2.1.1` aanwezig | Statistical forecast candidate/baseline, uncertainty | **REUSE EXISTING** |
| [statsmodels](https://github.com/statsmodels/statsmodels) | BSD-3-Clause | `statsmodels==0.15.0` in requirements | STL decomposition, diagnostics | **REUSE EXISTING** |
| [SHAP](https://github.com/shap/shap) | MIT | `shap==0.54.1` aanwezig | predictive feature attribution, geen business causation | **REUSE EXISTING** |
| [MLflow](https://github.com/mlflow/mlflow) | Apache-2.0 | `mlflow-skinny==3.18.0` aanwezig | modelruns & review traces | **REUSE EXISTING**, verifieer tracing compatibiliteit |
| [DuckDB](https://github.com/duckdb/duckdb) | MIT | `duckdb==1.5.5` aanwezig | local analytical queries on peer/finance CSV/Parquet | **REUSE EXISTING**, geen tweede authoritative DB |
| [LangGraph](https://github.com/langchain-ai/langgraph) | MIT | `langgraph==1.2.11` aanwezig | workflow orchestration/retry/checkpoint where existing service supports it | **REUSE EXISTING** |
| [HierarchicalForecast](https://github.com/Nixtla/hierarchicalforecast) | Apache-2.0 | nieuw, niet als directe dependency aangetoond | reconciled multi-level forecasts | **P1 SPIKE**, alleen bij gebleken forecast hierarchy gap |
| [SALib](https://github.com/SALib/SALib) | MIT (v0.5+) | nieuw | global sensitivity Sobol/Morris, controlled sampling | **P1 CANDIDATE** |
| [SciPy optimize/HiGHS](https://github.com/scipy/scipy) | BSD-3-Clause + bundled licenses | mogelijk indirect beschikbaar, moet exact gecheckt | LP/MILP/simple constrained optimization | **REUSE IF AVAILABLE** na test |
| [Google OR-Tools](https://github.com/google/or-tools) | Apache-2.0 | niet geverifieerd geïnstalleerd | discrete workforce/capex/assignment optimization | **P2 OPTIONAL** |
| [PyMC](https://github.com/pymc-devs/pymc) | Apache-2.0 + bundled notices | niet geverifieerd | Bayesian probabilistic models als echte behoefte | **NOT DEFAULT**; dure dependency |
| [EdgarTools](https://github.com/dgunning/edgartools) | MIT | nieuw | US EDGAR 10-K, filings, XBRL facts | **P1 PREFERRED** voor SEC |
| [Arelle](https://github.com/Arelle/Arelle) | Apache-2.0 | nieuw | validation/parse Inline XBRL and ESEF | **P1 PREFERRED** voor EU where accessible |
| [Docling](https://github.com/docling-project/docling) | MIT code, model weights individually licensed | nieuw | annual report PDF/table extraction fallback | **P1 PREFERRED** na model license/benchmark check |
| [pypdf](https://github.com/py-pdf/pypdf) | BSD-3-Clause | niet geverifieerd | PDF metadata/page handling if needed | **OPTIONAL** |
| [Apache ECharts](https://github.com/apache/echarts) | Apache-2.0 | niet als direct package bevestigd | dense peer/scenario distributions or heatmaps | **OPTIONAL**; first reuse existing SVG/React widgets |
| [OpenBB ODP V5](https://github.com/openbq-org/OpenBB) | Apache-2.0 **specifiek V5** | nieuw | aanvullende financial/market data adapter mits databronrechten | **RESEARCH ONLY**; geen alternate workspace |

\* Licenties hierboven zijn projectlabels, **geen afgeronde release-/juridische audit**. **OpenBB V4 was AGPL-3.0-only, V5 is Apache-2.0:** kies niet op vage projectnaam; pin V5 en controleer exacte package en provider. Document/licentie op code geeft geen rechten op gerapporteerde marktdata of gekochte sectorclassificaties. Docling modelweights hebben afzonderlijke voorwaarden. Behoud third-party notices in app/distributie waar toepasselijk.

**Actuele openbare bronverwijzingen gecontroleerd:**

- EdgarTools MIT en EDGAR/Python: https://github.com/dgunning/edgartools
- Arelle Apache-2.0: https://github.com/Arelle/Arelle
- Docling MIT code en modeluitzonderingen: https://github.com/docling-project/docling
- SALib MIT en Sobol/Morris: https://github.com/SALib/SALib
- HierarchicalForecast Apache-2.0: https://github.com/Nixtla/hierarchicalforecast
- OR-Tools Apache-2.0: https://github.com/google/or-tools
- OpenBB V5 license policy: https://github.com/OpenBB-finance/openbb-docs/blob/main/content-odp/python/faqs/license.mdx
- SEC data dev fair access: https://www.sec.gov/about/developer-resources
- ESMA/ESEF: https://www.esma.europa.eu/issuer-disclosure/electronic-reporting

**SEC fair-use detail:** SEC Developer Resources noemt maximaal tien requests/sec per gebruiker (over machines heen) en verlangt classificerende clientidentiteit, anders risico op blokkering. Een algemene README van een open-source parser vervangt die databronpolicy niet.

## N2. Wat níet opnieuw bouwen of installeren zonder reden

Geen tweede dashboardframework naast PackDashboard; geen nieuwe frontend stylekit naast Frontier; geen tweede agentruntime naast bestaande Sidekick/LangGraph; geen tweede MLflow naast bestaand tracking; geen losstaande grote OpenBB Workspace-app als FP&A UI; geen volledige datawarehousekopie per workspace; geen tweede Excel-model als bron van waarheid; geen apart RAG/OCR-indexsysteem voor elke feature; geen nieuwe financial solver als eenvoudig differentiërend financieel model al voldoende is.

---

# O. WORK, AGENTS, PERSONAL EN REPORTS

## O1. Work / Agent Workforce

Bestaande Work-interface met `Mine / Agent / All`, taaklijst/board, priority, status, due date, assignee, linked workspace, `Open`, agent run, review en deliverable. Voeg `workflow_step_id`, `gate_id`, `agent_final_review_id`, `finance_artifact_ref`, `scope`, `version_hash`, `due_at`, `blocking`, `approval_required` toe. Task card toont compact `Awaiting Head`, `Agent reviewing`, `Blocked`, `Ready` zonder volledige besluittekst in lijst.

**Task typen:** Budget submission, Driver change review, Forecast model review, Scenario decision, PR/PO reconciliation, Transfer approval, Monthly variance explanation, Position approval, Peer source validation, Postgate rework. AI-assigned task vereist geautoriseerde tool/policy; reviewagent kan tasks voorstellen, backend task creator autoriseert.

## O2. Agents / Personal AI Sidekick

**Interface:** bestaande chat met contextbalk (`company/BU, period, version`), voorbeeldvragen uit mockups, chattranscript en clear, optionele spraakinvoer/-uitvoer wanneer de bestaande configuratie dat toelaat; interactieve ResultChart/OpenUI widgets en evidence drawer. Voorbeelden: `Why is cash falling in June?`, `Which units drive the revenue variance?`, `How does a 5-day DSO increase affect cash?`, `Compare peers on ROCE`, `Which forecast model is eligible for release?`.

**Agent response contract:** user question → entitlement-scoped ontology/KPI/finance objects → verifieerbare engine outputs → explanation with evidence IDs/period/currency/version → optionally `Open in dashboard`, `Save scenario draft`, `Create task`, `Open workspace`, `Compare peers`. AI creëert geen officiële forecast, financiële approval of externe payment zonder gevraagde en geautoriseerde UI-actiestap. Noem prognoses en scenario's expliciet, niet als actuals.

## O3. Personal / Settings / Notification

User-specific dashboard favorites, preferred entity, default period, compact/detailed density, language, notifications, allowed tools within Admin grants; nooit eigen autorisaties vergroten. `Enable memory` of agent memory is platform-wide en wordt niet in module opnieuw gebouwd. Belangrijke meldingen: ownership suggested, deadline overdue, postgate finding, new approved snapshot, forecast drift, new peer source vintage — dedup en user scope.

## O4. Reporting, exports en documenten

- Jaarbudget, Forecastcyclus, Maandrapportage en Peers leveren XLSX/PPTX of pack waar bestaande exportservice dat ondersteunt; alle totalen moeten dezelfde frozen source version en rounding policy gebruiken als UI.
- Exports dragen as-of, entity, baseline, model/run, source/hash, scenario/peer review state, actor en `Simulated/Reviewed/Approved` label.
- Arabisch management pack via bestaand klantsjabloon waar beschikbaar en gevalideerd; geen geforceerde Arabische vertaling op ontbrekende data.
- Peer PDF-bewijs mag als bronlink/export citation worden meegenomen overeenkomstig bronrechten; geen automatische bulk-opslag/redistributie van niet-gelicentieerde originele jaarverslagen.
- Transcript export van agent is allowed binnen scope en krijgt gebruikte evidence referenties.

---

# P. REPRODUCEERBAARHEID, OBSERVABILITY, POLICY EN TESTS

## P1. End-to-end execution objecten (conceptueel)

`ModuleConfigurationVersion`, `WorkspaceRun`, `StepInstance`, `GateInstance`, `HumanDecision`, `OverrideDecision`, `AgentFinalReview`, `CapabilityInvocation`, `FinancialSnapshot`, `CalculationRun`, `ScenarioRun`, `ForecastRunReference`, `SourceVintage`, `EvidenceReference`, `VerificationResult`, `TraceReference`, `PeerFiling`, `ReviewedPeerKPISnapshot`, `ExportArtifact`.

Cruciale scheiding: graph checkpoint (herstartbare technische workflow), trace (telemetry/diagnostics) en officieel finance artifact (beslis- en publicatierecord) zijn verschillende objecten met verschillende retention en privacy. `agent_review` slaat referenties naar verificatieresultaten op; geen volledige vertrouwelijke brondata in algemene traces.

**Run correlation:** `tenant_id + workspace_id + step_id + gate_id + human_decision_id + agent_review_id + calculation_run_id + trace_id`; ieder log event heeft actor, role, type, timestamp, source version en outcome. MLflow tracing alleen met conforme redactie; aparte predictive training runs.

## P2. Non-functional requirements

- **Privacy:** HR salarissen en persoonlijke documentinhoud blijven scoped, geen leakage via suggested owners, peer document RAG, globale search of autocomplete.
- **Correctheid:** alle bedragen met currency/unit/scale; statement tie-outs met ingestelde tolerantie; false confidence/AI claims blokkeren publicatie.
- **Multi-tenancy:** API, data, cache, export, widgets en webhook/event volledig geïsoleerd. Tests op alle paden.
- **Security:** RBAC+resource ABAC, CSRF/idempotency/optimistic concurrency, secret handling, sandboxed document parsing, no arbitrary formula eval or unsafe SQL injection from config.
- **Durability:** worker crash/retry, replay, duplicate events, partial external actions, long monte-carlo/peer extraction jobs with progress/cancel/retry and no duplicate effects.
- **Performance:** Overview tile previews batchen en cachen op juiste scope, geen vier volledige dashboards tegelijk renderen. Planning rerun op getroffen DAG-partitions; wizard suggestions as-needed, agent review na gate async met zichtbare pending-state (no promise of instantaneous completion).
- **Accessibility:** keyboard semantics, focus trap in modal, visible focus, aria descriptions, screen-reader progress, no tiny labels to force 5 steps, no color-only status, high contrast, reduced-motion support.
- **Localization:** business labels English where screenshot-driven; support NL/EN/AR language and RTL only with tested layout; fiscal calendars and time zones validated.
- **Quality:** audit import/export parity, no stale approvals, all scenarios and peer snapshots reproducible at pinned engine/source versions.

## P3. Testniveaus

1. Contract tests: manifest, registry, stateful widget schema/permissions, new workflow loaders.
2. Finance unit tests: VAT/FX/period/model formulas where configured, GL and commitment matching, balance/cash reconciliations, driver change impact, budget/HR roll-forward.
3. Predictive tests: temporal leakage, comparable horizon, model accuracy/baseline, prediction bands and explanations.
4. Scenarios: branching, sensitivity finite differences, MC seeded replay, constraint infeasibility, no automatic financing beyond policy.
5. Workflow: wizard setup, variable count, deadlines, approver/Head override, postgate review state machine, stale/retry.
6. Peer: source rights, XBRL and PDF facts, definition comparability, review/exclusions, official link and reports.
7. Security: tenant/BU/costcenter isolation at route, query, chart, export, agent, cache and artifact; prompt injection from document cannot authorize new tools.
8. UI E2E: dashboard overview arrows/tiles/deeplinks, screenshot-driven cards, responsiveness, modals, focus, all roles, disabled state.
9. Regression: existing executive, credit-risk, predictive widgets, Tasks, Admin and module registry unchanged.

## P4. Acceptance matrix — minimaal te demonstreren 50 tests

| ID | Test | Acceptatiebewijs |
|---|---|---|
| UI-01 | `Dashboards` click vanuit elke route | Overview is eerste view, niet Planning |
| UI-02 | vier overview tiles | Elk opent juiste dashboard, dezelfde data als directe route |
| UI-03 | previous/next arrows en tabstrip | Route, history, disabled bounds, filters en access kloppen |
| UI-04 | keyboard op arrows/slider | Dashboardwissel niet bij slider `ArrowLeft/Right` |
| UI-05 | one/zero visible dashboard | correct aantal tiles, geen privilege fallback |
| UI-06 | Home `Prioritization/Projects/AI Insights/Cards/Tasks` | alle screenshotblokken, consistent gerekende tellingen |
| UI-07 | Cockpit donut/bar | dezelfde filtered data en bronverwijzingen |
| UI-08 | Planning tabs | exact Budget/Forecast/Scenarios/Workforce/Drivers |
| UI-09 | gecombineerd Drivers register+impact | geen duplicaat Driver Impact hoofdtab |
| UI-10 | Forecast widget subtabs | Forecast/Drivers/Model met één exacte run |
| UI-11 | Analyse-popup | behoud filter, dezelfde chart, evidence/actions/refreshed state |
| UI-12 | Deep links | open exact entity, period, project, case, version |
| UI-13 | responsive 1440/1366/1024/768/390 | geen overlap/clipping/minuscule labels; accessible |
| WS-01 | Projects kaarten | dynamische 4/5/6 stappen en juiste owners/blokker |
| WS-02 | New wizard 7 types | 6 fixed + Peer optional, juiste stapcount |
| WS-03 | wizard fiscal year/cutoff | valide of concrete blocker, geen silently default actuals |
| WS-04 | wizard owner suggestions | alleen echte authorized directory IDs, rationale en opt-out |
| WS-05 | deadlines afhankelijkheden | upstream gates en review buffer, geen paradoxale data |
| WS-06 | wizard create twice/retry | exact één workspace, all-or-nothing create |
| WS-07 | workspace data reference | projects bevatten geen finance-datakopie |
| GATE-01 | menselijke gate approve | status pending agent-review, niet meteen definitief |
| GATE-02 | agent pass | volgende stap pas na gevalideerde policy result |
| GATE-03 | agent advisory | FP&A Head accept/rework/override met reason |
| GATE-04 | hard finance fail + agent pass | gate blijft geblokkeerd |
| GATE-05 | Head override zakelijke finding | decision + postreview + audit exact hash |
| GATE-06 | Head probeert hard/tenant/SoD te overrulen | server weigert; reden zichtbaar |
| GATE-07 | source/model gewijzigd na Head signoff | postgate resultaat stale; gate herbeoordelen |
| GATE-08 | agent timeout/retry/crash | geen nep-PASS, geen dubbele events, pending state |
| GATE-09 | publish gate | published vs approved hash/totals gelijk |
| FIN-01 | finance closed actuals | scenario wijzigt geen afgesloten maanden |
| FIN-02 | scenario DSO increase | AR/collections/cash bridge + finance cap consistent |
| FIN-03 | three statements | P&L/BS/CF tie-out, no hidden plug |
| FIN-04 | budget PR→PO→GL | partial match zonder dubbeltelling |
| FIN-05 | workforce FTE | opening + movements = closing, kosten/cash timing |
| FIN-06 | Forecast bands | stored 80/95 bands consistent, sample/horizon in model details |
| FIN-07 | predictive explanation | geen SHAP what-if causal claim |
| FIN-08 | MC exact seed/config | numerieke reproducibility within tolerance |
| FIN-09 | optimization infeasible | zichtbaar infeasible, geen silent constraint relax |
| PEER-01 | XBRL fact to tile | exact filing ID/tag/context, normalisation + reviewer |
| PEER-02 | PDF parsed fact | page source + human validation, low confidence excluded |
| PEER-03 | mismatched EBITDA | warning/exclusion of reviewed normalization, nooit pooled silently |
| PEER-04 | 2 valid peers while min 3 | no fabricated percentile; coverage label |
| PEER-05 | amended filing | prior snapshot immutable, updated flagged for review |
| PEER-06 | forbidden source redistrib | export denies original content or permissible link only |
| SEC-01 | unauthorized cost center | API/cache/widget/export/agent 403/deny |
| SEC-02 | disable tenant A module | full module blocked only A; tenant B unchanged |
| SEC-03 | Admin without finance Head grant | geen zakelijke sign-off ondanks Admin |
| SEC-04 | Head role within own tenant | approves all business gates, no cross-tenant rights |
| REG-01 | Existing executive/credit risk | default views/assignments/permissions unaffected |
| REG-02 | Existing Predictive WidgetStudio | prior `forecasts` usage remains working with new placements |

**Test evidence voor iedere AT:** test- of Playwright-command, fixture IDs, git commit, response/result/visual screenshot path, pass/fail, reviewer en open gaps. Geen simpele groene checklist zonder bewijs.

---

# Q. CLAUDE CODE — AANPAK, FASERING EN VERPLICHTE OUTPUTS

## Q1. First read / repo inspection (geen nieuwe code voordat dit is gedaan)

Claude leest beide repositories en deze volledige spec; inventariseert bovenvermelde paden en ontdekt actuele tests/migrations/routes, screenshots, seeds, actuele branch & diff. Beschrijf bevestigde implementaties versus gedeeltelijk bestaand/nieuw. Voor ieder voorgesteld pad controleer of er een bestaand equivalent is. Maak `_existing_to_new_contract_map.md`. Controleer dezelfde tests vóór en na wijzigingen; werk bij voorkeur op eigen featurebranch en vermijd directe mutaties naar `main` zonder expliciete opdracht.

## Q2. Implementatievolgorde als verticale slices

**Wave 0 — Verify & protect existing:** SHA's, tests, design tokens, frontend/auth context, database migraties en feature flags, huidige registry/forecastwidget gedrag; documenteer baseline/testresultaten.

**Wave 1 — Module packaging and roles:** module manifest + contracts/fixtures, typed FP&A settings, Admin enable/status, resource permissions, Head super-approver policy, dashboard assignments, tests op tenant disable/access.

**Wave 2 — Dashboard Overview + small tiles:** nieuwe eerste Dashboards view, vier preview tiles, tabstrip/arrows, authorized order/filter persistence/deep links, Cockpit-koppeling en visual QA; niet alles tegelijk op Overview laden.

**Wave 3 — Finance foundation & dashboards:** canonical data objects/migrations, 3-statement calculator/DAG, datasets, Budget, Forecast, Workforce, Drivers, Budget Control, Actuals; shared popups en referenties. Eén deterministic scenario preview met financial tieout.

**Wave 4 — Projects/Wizard/Gates:** 7 variable templates, new workspace wizard with ontology suggestions/owners/deadlines, Workspace Detail, Tasks/Work integration, human gate policy, FP&A Head override, mandatory postgate agent review state machine; bewijs/test.

**Wave 5 — Forecasting + Scenario deep integration:** existing predictive run binds, Forecast/Drivers/Model widget placement, model passport, Scenario Engine four capabilities, one/two-way sensitivity, MC/constraints (advanced optional if not yet feasible, but contract & honest status), model governance and cash impacts.

**Wave 6 — Peer Benchmarking:** filing adapters SEC/XBRL first, PDF fallback, metric/sector ontology, review workflow, source inspector, peer dashboard, U.S. public data POC, MENA source policy. Gebruik geautoriseerde echte bronnen of duidelijk gescheiden synthetische fixtures.

**Wave 7 — Harden & release:** security/financial/eval/visual regressions, SBOM/licenses/provider terms, load, timeout/retries, export, 1440/768/390 screenshot comparison, docs/ADR, runbooks, CI gates, demo walkthrough.

**Do not delay correctness:** als complete scope niet direct bouwbaar is, lever eerst consistente, geteste vertical slice met expliciete `PROPOSED/NOT_ASSESSED` voor resterende functies. Nooit negeren of stilzwijgend schrappen; featurematrix blijft compleet.

## Q3. Concrete files/deliverables Claude moet opleveren

- `modules/budgeting_fpa/` volgens echte loadercompatibiliteit, inclusief `module.yaml`, data contract, dashboards, prompts, skills, agents, evals, tests.
- typed Admin FP&A settings + migrations + view, plus working module enable/disable.
- Dashboard Overview / tiles / arrows / tabs met variabele roltoegankelijke bestemmingen en tests.
- Alle dashboardcomponenten en kleine tile/popup widgetvarianten binnen bestaande framework, plus widget contract/placement extension.
- Governed workspace templates (6+optional peer), gate state machine, postgate review agent/policy integration, Head override, task links, audit.
- New Workspace Wizard inclusief scope/periode/reference selection, ontology-based suggestions, editable owners/tasks, deadline planning, summary+atomic creation.
- Canonical data mappings for demo tenants (Cedarline/Qarnet), deterministic fixture generator, documented additional missing data, evidence refs.
- Shared planning financial calculator and scenario impact/sensitivity/feasibility integrations, official predictive binds, forecast model passport.
- Peer data source adapters and sector KPI catalogue, validation pipeline, source inspector and reviewed snapshots.
- README `RUN_AND_VERIFY.md`: setup, migrations, feature flags, fixtures, test commands, run UI, how to inspect gating, screenshots and limitations.
- `FEATURE_IMPLEMENTATION_MATRIX.md`: feature IDs/paths/tests/screenshot/proof/status, no unsupported green status.
- `OPEN_SOURCE_LICENSE_REGISTER.md`: exact pinned versions, licenses, NOTICE, dependencies, modelweights/provider rights, compliance status.
- `SECURITY_AND_GOVERNANCE_TEST_REPORT.md`: tenant isolation, Head override, postgate review, admin roles, data rights.
- `UI_VISUAL_QA.md`: Playwright screenshot paths for home, dashboard overview/all dashboards, projects, wizard each step, all modals, sample reviewer statuses at multiple viewports; comparison to user screenshots.
- Final summary with actual code changes, test results, known blockers, release mode. No simulated success claims.

## Q4. Review and definition of done

A feature is **Done** only if: (1) approved scope/functional behavior built; (2) integrated with existing platform stack and admin; (3) actual data/engine contract; (4) permissions/tenant isolation; (5) evidence/versions; (6) unit/integration/E2E tests passed; (7) screenshot UX check; (8) docs/licence notices; (9) no known data fabrication; (10) regression passed. `Spec complete` does not mean `Code complete`.

---

# R. TRACEABILITY — NIKS VERGETEN UIT BRONNEN EN SCHERMEN

| Gesprek-/bronvereiste | Secties hierboven | Verificatie |
|---|---|---|
| Screenshots Home & Projects (light Frontier) | C4, F1, F2 | screenshot key components, no removed bars/cards |
| Dark Planning Forecast/Scenarios/Workforce/Drivers | D2, E, L | all controls preserved and mapped to engines |
| ECL Analysis/Evidence popup pattern | E3 | header, chart, why flagged, actions, show evidence, refresh |
| Earlier four Scenario capabilities M05 | L2 | C01..C04 + ten feature specs |
| Driver Library+Impact merged | A1 D05, D2.5, E | one Drivers main tab |
| Forecast/Drivers/Model existing widget | D2.2, E4, L4 | exact run/snapshot model passport |
| Per-user dashboard + cockpit | C2–D5, H | role-/tenant-/scope-based access |
| New Dashboard Overview first under Dashboards | C3 | four tiles, arrows, tabstrip, keyboard, deep links |
| Workspaces 7 and variable steps | F3 | 6/5/4/5/5/4/4 default |
| New workspace wizard | I1–I4 | type, scope, period, owners, ontology AI, deadlines, review |
| Agent review after **every gate** | G1–G5 | after human decision, independent verified final review |
| FP&A Head approve/override all business gates | H1–H3 | all seven, exact version and reason, hard limits excluded |
| All existing Admin settings, integration | B, J | module registry, Admin Modules, people, dashboard, Tools, Predictive, Data |
| Peer benchmark from published annual reports | D5, K, M | source XBRL/PDF/citation, reviewed comparable sector KPIs |
| Open source reuse and licenses | N | package choices and explicit data licensing |
| Demo two fictitious companies/ERPs | M6 | Cedarline/Qarnet separate currency and identity |
| Financial 3-statement reconciliations and Budget Control matches | L3, M | closed actuals, working capital and debt, no plugs |
| Governed Work and Sidekick/agent harness | O, G | shared task/agent interface, not second runtime |
| Acceptatie, performance, security, UI QA | P–Q | 50 named checks and deliverable reports |

# S. BRONREGISTER EN IMPLEMENTATIEWAARSCHUWINGEN

**Private repo code references, verified on listed commits (required reread if HEAD differs):**

- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/_platform/registry.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/modules/_platform/contract.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/tenancy.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/packs/admin.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/packs/dashboards.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/packs/insights.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/packs/library.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/admin/AdminModules.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/admin/AdminShell.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/packs/PackAnalysis.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/predict/ForecastChart.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/predict/DriversTab.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/predict/ForecastWidget.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/frontend/components/predict/WidgetStudio.tsx
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/predict/insights.py
- https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/auto_ontology/server/predict/governance.py
- https://github.com/ayoubse/Frontier-Finance/tree/main/mockup
- https://github.com/ayoubse/Frontier-Finance/blob/main/full-spec/docs/spec/modules/M02_semantic_planning_model_and_calculation_engine.md
- https://github.com/ayoubse/Frontier-Finance/blob/main/full-spec/docs/spec/modules/M05_scenarios_sensitivity_and_optimization.md
- https://github.com/ayoubse/Frontier-Finance/blob/main/full-spec/docs/spec/modules/M11_cash_treasury_and_working_capital.md
- https://github.com/ayoubse/Frontier-Finance/blob/main/full-spec/docs/spec/modules/M12_integrated_statements_and_strategic_planning.md

**Geleverde bronnen in gesprek:** `/mnt/data/Geplakte tekst(4).txt`, `/mnt/data/Frontier_Finance_Budgeting_FPA_Module_Integration_and_Peer_Benchmarking_Spec.md`, de light Home/Projects screenshotbijlagen, donkere Planning/Workforce/Drivers/Forecast en analysepopups. De paden zijn **lokale broncontext van deze levering**, niet gegarandeerd beschikbaar binnen een externe Claude-run; daarom bevat dit document alle kernbeslissingen en moet Claude de bestanden/screenshots in het werkproject zelf ophalen indien aanwezig.

**Provenance discipline:** De repositoryverwijzingen tonen dat relevante code/manifesten bestaan, niet dat deze volledige spec al functioneert. Alle genoemde nieuwe endpoints/schema's/FP&A-stores/workflows/Head grants zijn **PROPOSED** totdat tests ze bevestigen. Document- en bronlicenties worden pas finaal na exacte release/terms-audit geaccepteerd. Bij gebrek aan data: toon een eerlijke empty state, maak een named fixture of stop met blocker; **nooit** financieel bewijs of publieke jaarverslag-KPI's hallucineren.

**Eindinstructie aan Claude:** Lever één modulair geïntegreerde Frontier Finance-uitvoering die de rustige screenshot UX intact laat, met **Dashboards Overview als verplichte eerste bestemming, variabele governed workspaces, wizard met ontology-onderbouwde AI-suggesties, FP&A Head superapproval en na elke gate een verplichte laatste agentreview**, nauwkeurig gekoppelde Forecast/Scenario/Driver-widgets en geverifieerde sectorbenchmarking. Rapporteer wat werkelijk getest is en wat nog niet.

---

## Addendum — M7 Scenario & Decision Intelligence and ALL FP&A dashboards (22 November 2026)

**Status:** new product direction / UI-integration design only; the historical v2.0 implementation brief above remains intact. For the current approved dashboard integration decision, use [M7 cross-dashboard map](M7_CROSS_DASHBOARD_INTEGRATION_MAP.md), [M7 product + engine contract](../scenario/M7_SCENARIO_DECISION_INTELLIGENCE_PRODUCT_SPEC.md), [Metric forecast inventory](../scenario/M7_METRIC_FORECAST_INVENTORY.md) and [GTM story](../product/M7_GTM_DECK_OUTLINE.md).

**No new FP&A cockpit or duplicated M7 global navigation:** the existing `budgeting_fpa` module's **12 declared dashboard IDs** remain in force. Key homes: **Forecast & Outlook** owns selectable multi-metric model forecasts and metric explorer; **Scenario Planning** owns simulations / Scenario Evaluation (Compare/Optimize/Risk), detailed Monitoring & Outcomes and FY+1 Target Recommendation report; **Executive Overview** summarizes decision signals; **Performance & Variance** and **Actuals & Variance** expose contextual Explain Drivers; **Budget Control** provides constraints; **Peer Comparison** provides evidence for target ambition; **Cycle & Process** shows review status; **Data & Configuration** shows metric/driver readiness; **Planning** and the target process own budget handoff.

**Explain Drivers is cross-screen**, not a standalone dashboard, and distinguishes ML association/SHAP from formula-based scenario causation. AI Sidekick is contextual and the **WS6** decision workflow and **`pp_targets_fy` target package approval** remain separate human-owned processes.

**FY+1 Annual Target Recommendation Report:** versioned Conservative/Recommended/Stretch proposals grounded in a pinned approved outlook, documented drivers/actions, risk and feasibility; no automatic official budget. A complete deterministic target-recommendation policy, M7-specific export and Dashboard/Work handoff must be built and verified before release.
