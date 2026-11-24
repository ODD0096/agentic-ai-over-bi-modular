# FRONTIER FINANCE — POST-STEP-09 SPEC 11
## Admin Control Plane, Customer Journey Explorer, Engine Governance, Company Brain & Memory, Audit, Legacy Decommission and Platform Acceptance

**Status:** volledige implementatiespecificatie + onafhankelijke ontwerp-review; **NIET in de repository doorgevoerd**.  
**Datum:** 13 november 2026  
**Repository:** [`ayoubse/Agentic-AI-over-BI`](https://github.com/ayoubse/Agentic-AI-over-BI), `main` gecontroleerd op commit `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f`.  
**Prioriteit:** governable MVP voor één synthetische Qarnet Energy-tenant, daarna gecontroleerde multitenant-uitrol.  
**Relatie:** **tweede en laatste** aanvullende spec na Steps 01–09. Spec 10 bezit Project Space, processtappen, human accountability, Task Cockpit, AI Cowork en artifact-UI. Deze Spec 11 bezit **alle adminschermen, governance, customer journey-inspectie, memory governance, platformaudit, legacyuitfasering en end-to-end acceptance**.

> **Productcorrectie** — Admin is geen kopie van de Customer Workspace. Standaard ziet een admin **wat geconfigureerd is, waarom een capability veilig is, wie accountable is en wat operationeel aandacht nodig heeft**. Een echte customer UI (zoals Performance & Control) verschijnt **uitsluitend** na `Preview customer screen` in een afgeschermde modal/nieuw venster, nooit als hoofdinhoud van het Admin Dashboard. De Journey Explorer is een navigatie- en inspectie-instrument, geen parallel FP&A-dashboard.

---

# 0. Eerst reviewpunten oplossen — feitelijke status en releasecriteria

## 0.1 Repo-feiten (bevestigd, niet verondersteld)

| Huidig component | Werkelijk bestaand gedrag | Doeluitbreiding |
|---|---|---|
| `frontend/components/admin/AdminShell.tsx` | Centrale Admin-shell met Overview, People, Modules, AI Library, Work, Predict en Data-menu | Navigatie consolideren tot duidelijke domeinen, zonder tweede Admin-app |
| `AdminOverview.tsx` | Getelde mensen, vragen, dashboards, models, activity | Readiness/risico, blockers, eigenaars en controleerbare incidenten toevoegen |
| `AdminFpa.tsx` | Module switch, settingsversies en FP&A-datascope | Finance module governance zonder legacy FP&A UX; exact rechten en wijzigingen |
| `AdminLibrary.tsx` | Tools, skills, prompts en tenantversies | Agent Studio, evaluaties, trust- en delegatiecontracten |
| `AdminModules.tsx` | Module activation, tenant defaults | Capability health, engine dependencies en safe deployment gates |
| `frontend/app/admin/processes/*` + `work` backend | Process Studio, rollen, policies, Work monitor | Per-step governance, persoonsagents, SoD-tests en human accountability |
| `frontend/app/admin/metrics` + `metrics/registry.py` | Approved metric versions in force | Data product/metric/ontology version dependency inspectie |
| `/settings/connections`, semantic input/compilation, zones, tags, rules, PII | Bestaande data/semantic beheerlinks | Doorlopende customer onboarding, data quality en lineage control plane |
| `/settings/predictive/governance`, `predict/forecasts.py` | Official vs exploratory forecastgovernance | Forecast engine panel met pinned model/forecast runs |
| `auto_ontology/harness/admin_view.py`, `gateway.py` | Capability catalog, usage en policy checks | Context-/agent-/skill policies en evals in één inspector |
| `auto_ontology/harness/rag/ingest.py` + `store.py` | Source lifecycle, ACL-documentindex en evidence | Governed Company Brain + lifecycle Memory; niet als bestaande full memory claimen |
| `auto_ontology/server/semantic_compilation/router.py` | Trigger/status voor semantic compilation | Explainable ontology impact / change approval / deployment receipts |

**Niet bevestigd door repo:** actief geschedulerde productie-Dagster, volledige governable long-term memory, een productie-end-to-end Scenario Simulation/Optimization Engine, Customer Journey Explorer als echte live control surface, succesvolle Google Drive artifact export vanuit Work, afgeronde codefixes voor reviewpunten Steps 01–09. Spec 10 heeft zijn eigen blockers; Spec 11 mag ze niet 'approved' renderen zonder bewijs.

## 0.2 Verplichte uitvoeringsvolgorde

1. **Review-fix gate:** inventariseer alle eerder geconstateerde P0/P1-bevindingen en implementeer noodzakelijke codecorrecties per repo PR. Geef elke bevinding `FIXED+PROVEN`, `NOT_APPLICABLE+EVIDENCE` of `BLOCKED+OWNER`. Een spec is geen bewijs van een codefix.
2. **Admin-registry contract:** één overzicht van capabilities, owners, status, dependencies, policies en bewijs, via bestaande bronnen; geen nieuwe business engine.
3. **Governance & controls:** read-only inspectie eerst; echte acties alleen via bestaande/uitbreide API's met reason, approval, version preconditions.
4. **Data/ontology & memory:** bronversies en ACL; private Company Brain niet zonder certificering naar geheugen schrijven.
5. **Engine/agent governance:** model en promptversies, policy as-executed, evals, finance correctness.
6. **Customer journey explorer:** default admin config/health; customer screen alleen afzonderlijke, gelabelde preview.
7. **Controlled legacy retirement:** feature flags, route mapping, backward compatibility en replay-verificatie.
8. **E2E acceptance:** één complete W01-testtenant met ondertekend manifest, plus negatieve security/SoD/G6-consumer tests.

**Geen voortgang als procent productie gereed afleiden uit geschreven specificaties.** De vraag "wat draait echt?" moet met live run receipt en gedeployde versie worden beantwoord; bij ontbrekend bewijs `NOT_VERIFIED`.

---

# 1. Definitieve scheiding Admin versus Customer Workspace

## 1.1 Productmenukaart

```text
FRONTIER FINANCE / CUSTOMER WORKSPACE              FRONTIER FINANCE / ADMIN
├─ Performance & Control                          ├─ Control Center & Readiness
├─ Planning & Decision Intelligence               ├─ Customer Journey Explorer (inspectie)
├─ Projects                                      ├─ Onboarding & Access
│  ├─ Overview                                   ├─ Data Integration & Quality
│  ├─ Process Steps → all step workspaces         ├─ Ontology & Semantic Studio
│  ├─ Tasks & People (+ human accountability)      ├─ Company Brain & Governed Memory
│  ├─ Artifacts & Evidence                        ├─ Engines & Models
│  └─ Activity / Audit & Outcomes                 ├─ Agents, Skills, Prompts & Evals
├─ Task Cockpit → Work with AI                    ├─ Widget, Module & Process Governance
└─ My Sidekick / Documents                       ├─ Storage/Drive & Sharing Policies
                                                 └─ Audit, Releases & Operations
```

In Admin **NIET**: dagboekachtige Work Chat van een medewerker, aanmaak van persoonlijk budgettaskresultaat als eindgebruiker, volle revenue chart zonder governancecontext, wizard voor echte BU-submission. Die horen in Customer Workspace. Admin mag **een veilige preview simuleren** voor configuratiecontrole en training, met consent/impersonation controls en illustratief label.

## 1.2 Admin UX — eenvoudig én geavanceerd

**L0 / Overview:** titel, één zakelijke status met bronbewijs, eigenaar, impact, laatste test/deployment en eerstvolgende zinvolle actie.  
**L1 / Configure:** gerichte taak, gerelateerde entiteiten, bulksearch/filter, preview-impact, versieverschil, reden, onafhankelijke approval waar vereist.  
**L2 / Inspect advanced:** traces (model/prompt/tool/policy), immutable version vector, lineage, raw engine check receipt, ACL/policy decision, run cost, failure diagnostics, audit chain. Dit is een drawer, geen standaard startscherm.

**Maturityveld:** `DESIGN_ONLY`, `CODE_PRESENT`, `INTEGRATED`, `TEST_VERIFIED`, `PRODUCTION_ACTIVE` **los** van businessstatus `NOT_CONFIGURED`, `DRAFT`, `AWAITING_REVIEW`, `ACTIVE`, `DEGRADED`, `BLOCKED`, `RETIRED`. Geen decoratieve groene badges of fictieve gezondheidspercentages zonder telemetry.

## 1.3 Basislayout 1440px

```text
┌─ Admin / Qarnet Energy · Demo tenant · Non-production ─────────────────────────┐
│ Control Center > Engine Governance                     [Search] [Audit] [Help] │
├────────────────┬───────────────────────────────────────────────────────────────┤
│ CONTROL CENTER │ Financial Calculation Engine                              │
│ EXPERIENCE     │ Status: CODE_PRESENT | Deployment: not verified          │
│ ACCESS         │ Owner: Finance Platform | Last verified: unavailable     │
│ DATA           │ [View dependencies] [Run governed test] [Open settings]  │
│ ONTOLOGY       │ ----------------------------------------------------------│
│ MEMORY         │ Inputs / Outputs / Checks / Policy / Versions / Incidents  │
│ ENGINES        │                                                        ...│
│ AGENTS         │ [Inspect advanced drawer →]                               │
│ WORKFLOWS      │ ----------------------------------------------------------│
│ GOVERNANCE     │ Recent evidence receipts, real execution/approval status │
│ OPERATIONS     │                                                           │
└────────────────┴───────────────────────────────────────────────────────────────┘
```

Admin titel = capability/configuration; never cloned Performance dashboard. Het customer dashboard mag verschijnen via expliciete knop `Preview customer screen` in een modal met header `Illustrative preview` of `Live read-only — authorized scope`.

---

# 2. Admin hoofdstructuur — zes clusters met relevante screens

## 2.1 Definitieve navigatie

| Cluster | Inhoud | UX-regel |
|---|---|---|
| **Control Center** | Readiness, blockers, setup checklist, Experience Studio | Eén scherm zegt wat aandacht nodig heeft |
| **Organisation & Access** | Onboarding, tenants/environments, users/roles, grants/SoD, SSO, teams | Rechten via effectieve permissions testen |
| **Data & Knowledge** | Connections, ingestion/Dagster status, DQ, catalog, ontology, metrics, data products, Company Brain, Memory | Vertrouwen in data en kennis apart zichtbaar |
| **Intelligence & Modules** | Module catalog, engine center, forecasting, AI agents/skills/prompts, widgets & model governance | Codepresentie is niet gelijk aan productready |
| **Work & Governance** | Process Studio, accountable person policies, approvals, Work monitor, finance gates, publications | Geen uitvoer van customer tasks in Admin |
| **Platform Operations** | Audit, events, deployment, observability, AI cost, storage/Drive, backups, incidents | Diagnose/incidentafhandeling en herstel |

**Bestaande paden blijven** tijdens cutover en worden gegroepeerd in vernieuwde nav zonder duplicatie: `/admin`, `/admin/fpa`, `/admin/modules`, `/admin/people`, `/admin/metrics`, `/admin/prompts`, `/admin/skills`, `/admin/tools`, `/admin/processes`, `/admin/work-monitor`, `/admin/work-policies`, `/settings/connections`, `/settings/pii`, `/settings/predictive/governance`.

## 2.2 Schermcatalogus — 30 Admin-weergaven en primaire gebruikersactie

| ID | Naam / route (voorstel) | L0: status | Primaire L1-actie | L2 inspectie |
|---|---|---|---|---|
| ADM-01 | `/admin` Control Center | Readiness en impact | Fix/assign issue | Deployment/run receipts |
| ADM-02 | `/admin/experience` Journey Explorer | Fase en maturity | Kies fase / inspect | Backend/policy/source mapping |
| ADM-03 | `/admin/onboarding` Org Setup | Setup progress per gate | Connect/scope/configure | Provision receipts |
| ADM-04 | `/admin/people` People & Roles | Accountable people, SoD conflicts | Assign/revoke with review | Effective permissions diff |
| ADM-05 | `/admin/access/scopes` Data Scopes | Entity/BU/CC coverage | Request/approve scope | Exact row-level authorization trace |
| ADM-06 | `/admin/access/sso` Identity & SSO | Provider + MFA policy | Test sign-in/rotate | Event/claim audit |
| ADM-07 | `/admin/data/connections` Connections | Health + source owner | Connect/test/revoke | Connector version/secrets redaction |
| ADM-08 | `/admin/data/pipelines` Data Operations | Asset freshness, run failures | Retry authorized pipeline | Dagster lineage/run hash if installed |
| ADM-09 | `/admin/data/quality` Quality & Certification | Failed DQ checks | Assign steward / certify | SQL check evidence/tieout |
| ADM-10 | `/admin/data/catalog` Catalog | Sources and data ownership | Explore/search | Physical schema + ACL |
| ADM-11 | `/admin/ontology` Ontology Studio | Business concepts/relationships | Propose link/change | Semantic graph diff/lineage |
| ADM-12 | `/admin/metrics` Metric Registry | Approved metric versions | Propose/approve metric | Formula compiler/owner/impact |
| ADM-13 | `/admin/data/products` Data Product Registry | Certified/published versions | Review publication | Full source→gold→consumer lineage |
| ADM-14 | `/admin/knowledge` Company Brain | SOP/contract/document coverage | Add/update/revoke source | Evidence passage/ACL/index version |
| ADM-15 | `/admin/memory` Governed Memory | Approved/revoked/expiring memory | Review proposals | Provenance/retention/delete receipts |
| ADM-16 | `/admin/modules` Module Catalog | Enabled and dependencies | Activate/deactivate safely | Module contract and test receipts |
| ADM-17 | `/admin/engines` Engine Center | Engine maturity/readiness | Select engine, run diagnostic | Version/input/output/verification |
| ADM-18 | `/admin/forecasting` Forecast Governance | Models, official releases | Approve/revoke deployment | MLflow/model hash/shap receipt |
| ADM-19 | `/admin/agents` Agent Registry / Builder | Active agents and owners | Compose/review/publish | Prompt/tool/policy versions |
| ADM-20 | `/admin/skills` Skills & Tools | Allowed/blocked capabilities | Bind skills, view policies | Input schemas, execution traces |
| ADM-21 | `/admin/prompts` Prompt Library | Approved prompt versions | Draft/change/compare | Exact deployed prompt hash |
| ADM-22 | `/admin/ai-evals` Agent Evaluations | Last verified eval outcomes | Run gated evaluation | Golden cases, sampling, regressions |
| ADM-23 | `/admin/widgets` Widget Registry & Studio | Certified/draft widgets | Configure/publish/retire | Data binding/source/version |
| ADM-24 | `/admin/processes` Process Studio | Published W01–W07 template versions | Create/review/activate template | Gate graph, diff, SoD |
| ADM-25 | `/admin/work/governance` Work Controls | Work health, human ownership gaps | Review policy, resolve issue | Exact task gate traces |
| ADM-26 | `/admin/governance` Governance Center | Required approvals, policy conflicts | Approve changes with SoD | Decision receipts and audit |
| ADM-27 | `/admin/publications` Financial Publications | G5/G6 and consumers | Inspect/retry delivery | Version vector and outbox |
| ADM-28 | `/admin/storage` Connections & Storage | Drive/SharePoint destination health | Connect / set DLP | Export receipts, ACL and retention |
| ADM-29 | `/admin/operations` Operations | Incidents, lag, cost, SLO | Investigate/retry | Correlation ids, logs |
| ADM-30 | `/admin/audit` Audit & Retention | Audit chain/retention health | Search/export authorized | Manifest hash, actor and events |

Routes are **proposals**. Existing native routes should redirect to the same code module; don't build duplicate admin UI/server engines. Preview/instructions may exist at new routes before full backend integration only if marked `DEMO/DESIGN`.

---

# 3. Customer Journey Explorer — inspectie, geen standaard klantdashboard

## 3.1 Customer journey end-to-end

| Journey | Klantmoment | Admin ziet standaard | Optionele preview | Engines / bewijs |
|---|---|---|---|---|
| J00 | Product onboarding | Tenant, users, module flags en setup | Organisation welcome | Provision, identity, license |
| J01 | Data connection | Connectors, status en permissions | Customer data availability card | SQL/SAP/SharePoint connectors |
| J02 | Pipeline / DQ | Actuals cutoff, failed controls, steward | Data quality summary | Dagster or implemented pipeline, DQ receipts |
| J03 | Ontology / Semantic | Metric/relationship status + impact | Search/company concepts | Semantic compiler, metric registry |
| J04 | Widget Library | Version/publish/ACL status | Choose widget preview | Widget registry, data products |
| J05 | AI & Company Brain | Agents/skills/prompts/knowledge review | Sidekick sample | Harness, RAG, prompt versions |
| J06 | Project creation | Process template, roles, readiness | New Project Wizard | Work runtime, scope, W01 |
| J07 | Process Step Workspace | Step config, named accountable owner, forms | G1–G6 step preview | Work step instances, approvals |
| J08 | Financial Baseline | DQ/baseline certification and source status | Performance & Control preview | Finance statements, diagnostics |
| J09 | Targets | Target version and approval policy | Target Studio preview | Target allocation + drivers |
| J10 | Budget & Submissions | BU coverage, owner policy, G2/G3 controls | Budget Editor/BU panel | Budget engine & reconciliations |
| J11 | Scenario & Optimization | Engine maturity/constraints | Scenario/optimization demo | Governed engine runs or `NOT_READY` |
| J12 | AI Cowork | Personal agent policy, skills, interview config | Task Cockpit sample (no write) | Work/Agent runtime + evidence |
| J13 | G4–G6 & Publish | Approval/SoD, publish/consumer receipts | Gate detail read-only | Finance, Work, publication outbox |
| J14 | Completed audit | Audit manifest, missing downstream receipts | Audit & Outcomes read-only | Work audit + data product lineage |
| J15 | Memory & learning | Memory proposal review/retention/ACL | Context evidence sample | RAG and proposed memory lifecycle |

**Note:** de eerdere Master gebruikte 15 journeyfasen J00–J14; de nieuwe versie voegt **J15** expliciet toe voor memory. Dit is een bewust ontwerpvoorstel, geen claim dat 16 journey-schermen al geïmplementeerd zijn. `J07` step-workspace preview bevat G1–G6 screens uit **Spec 10**, niet een tweede build.

## 3.2 Default canvas: Admin Controls

```text
┌─ ADMIN / EXPERIENCE / J08 Financial Baseline ────────────────────────────────┐
│ [J00][J01][J02][J03][J04][J05][J06][J07][J08][J09] ...                    │
│                                                                             │
│ Financial Baseline Readiness                                                 │
│ Owner: Data Steward | Actuals through Oct 2026 | Verify status: NOT TESTED  │
│                                                                             │
│ SOURCE       QUALITY         METRICS         ENGINE          ACCESS         │
│ ERP GL       DQ receipts     KPI definitions Finance checks Scope grants   │
│                                                                             │
│ [Inspect control failures] [View source lineage] [Run validated test]       │
│                                                                             │
│ [Preview customer screen]        [Inspect advanced engine trace]            │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Default:** `Admin controls`. Er is geen `Customer View` als automatisch geselecteerde standaardtab. Alleen geautoriseerde klikken op `Preview customer screen` openen een apart, duidelijk gelabeld frame. Geen verborgen admin route die automatisch financiële klantwidgets live aanroept.

## 3.3 Preview-vormen

- `Illustrative / Design only`: synthetische data, **zichtbaar** watermark. Geen live status of klikbare muterende controls.
- `Live read-only`: alleen als admin een geldige business read scope heeft of expliciete geautoriseerde testpersona met trace/audit; niet stilzwijgend gegevens van een andere gebruiker impersoneren.
- `Preview states`: `Default`, `No data`, `Blocked`, `Pending approval`, `Approved`, `Failed`, `Stale`, `Read only`, `Insufficient permissions`, `Agent unavailable` — visueel consistent, backend-state bij live mode.
- `Inspect advanced`: technische contract, audit, engine/source version, API status; geen klantdashboardkopie.
- Previews tonen nooit extra echte SAP/HR/doc data buiten de rechten van de requestor. Geen kunstmatige `100% health` zonder echte metrics.

## 3.4 Engine selectors per journey

J08 Baseline = Financial calc, Diagnostics, DQ; J09 Targets = driver/target engine; J10 Budget = budget/reconciliation engine; J11 Scenario & Optimization = individueel preview en status; J12 Cowork = agent/skills/interview/artifact; J13 = G5/G6 publication; J15 = RAG/Memory. Elke engine inspector toont: `status`, `input_refs`, `output_refs`, `run_id`, `model/engine version`, `validation receipts`, `source hash`, `metric/ontology version`, `actor`, `audit correlation`, `open blocker` en `test proof`. Ontbreekt bewijs dan `UNKNOWN` / `NOT_VERIFIED`.

---

# 4. Onboarding — een uitvoerbare klantreis met gates

## 4.1 Onboarding fasen in Admin

| Fase | Config screen | Controles / exitcriteria |
|---|---|---|
| 1. Organisation | Region, tenant ID, environment, currency, fiscal year, legal entities | Correcte tenancy/data residency, ownership en audit initialization |
| 2. Identity & Roles | SSO, MFA, users, role owners, named project lead and controller | Test-login en SoD policy, no default all-access |
| 3. Connect data | ERP SQL/SAP/SharePoint/ops/HR/treasury | Connector least privilege, credential encryption, read-only where possible |
| 4. Prepare & quality | Catalog, mappings, source versions, DQ and reconciliations | source→raw→quality→certified data product proof |
| 5. Ontology & metric | Terms, GL mappings, hierarchy, approved KPI formula versions | Semantic compile, lineage, effective dates, review |
| 6. Enable modules | FP&A, forecasting, scenarios, optimization (only if ready), widgets | Module-specific readiness; blocked caps not shown as ready |
| 7. Configure AI | Agents, skills, prompt, tool policies, memory/knowledge | Evals, owner, source ACL, cost limits |
| 8. Work & governance | Process templates W01–W07, roles, approvals, project/task governance | Gate test, named accountability, workflow version pinned |
| 9. Data publication | Consumer contracts, dashboard bindings, data products | No mixed old/new budget versions, TTL/refresh receipts |
| 10. UAT & launch | Qarnet test run, incidents, legal/retention DLP | Independent signoff + rollback plan + go/no-go |

No production-ready flag based solely on setup-checkbox completion. A successful demo is not a signed production control.

---

# 5. Data Integration, Quality and Data Products — governance per engine

## 5.1 Data management principles

- Reuse existing project `FRONTIER_FINANCE_DATA_INTEGRATION_MANAGEMENT_SPEC_v1.1.md`. SAP/SQL/documents are **source categories**, not evidence of live connector availability.
- Pipeline stages: `source → raw → normalized/silver → finance-quality/gold → certified data product → metric/widget/engine consumers`; each stage has run status, data vintage, row counts, failing checks and owner.
- Dagster is a suitable orchestration framework only where genuinely installed and verified; not duplicate Work task orchestration. Data pipelines should be asset-oriented, versioned, replayable, with failure receipts and idempotent publication.
- Dataset version vector includes tenant, fiscal cutoff, entity hierarchy version, GL mapping, FX source/rate vintage, classification, source hashes, DQ receipt and published data product version.
- Business metrics independent of presentation. `metrics/registry.py` approved versions in force; unapproved formula changes cannot silently alter official dashboard widget figures.
- At least one complete source-to-metric drilldown must explain Revenue, EBITDA, closing cash, budget commitments; if source lineage is computed/ambiguous, say so explicitly.

## 5.2 ADM-07 Connection Detail

**Top:** `ERP General Ledger / SQL`, connection owner, environment, last successful job, permission class, secrets stored as redacted reference.  
**Actions:** `Test connection`, `Scan catalog`, `Preview mapping`, `Rotate credentials` (step-up), `Disable source`.  
**Inspector:** exact connector version, database/schema, allowed read paths, network/secret provenance, last error and audit; **no plaintext passwords**.

## 5.3 ADM-08 Pipeline Operations

Tabs `Assets`, `Runs`, `Incidents`, `Dependencies`; card shows run ID, source vintage, duration, processed/failed records, schema drift, retry status, parent/child lineage. `Run` actions require allowed environment and reason. A pending pipeline is not a failed finance control; separate reporting.

## 5.4 ADM-09 Data Quality

Rules `completeness`, `type/key validation`, `GL tieout`, `P&L sign`, `BS equality`, `cash reconciliation when source supports`, `commitment dedup`, `FX date`, `scope`, `period close`, `source DLP`. Show check ID, severity, sample rows only if authorized, threshold source, owner, release blocker. Steward may submit exception proposal but hard financial controls cannot be overridden via Admin button.

## 5.5 ADM-13 Data Product Registry

List `Financial Actuals`, `Financial Baseline`, `Approved Targets`, `Budget Candidate`, `Approved Budget`, `Published Budget`, `Official Forecast`, `Scenario Result`, `Optimization Proposal` with **separate** draft/approved/certified/published states. Fields `producer`, `approved_by`, `source_ref`, `metric_version`, `effective_at`, `consumer`, `status`, `last delivered`. Consumer-specific `DELIVERY_PENDING/VERIFIED/FAILED` visible; source-of-truth remains immutable internal artifact.

---

# 6. Ontology & Semantic Studio — zakelijke betekenis, geen data-explorer duplicaat

## 6.1 Business-facing screen

```text
ADMIN / DATA & KNOWLEDGE / ONTOLOGY STUDIO
Business concepts                       Relationships
  Legal Entity                          Entity ─has→ Business Unit
  Business Unit                         BU ─owns→ Cost Center
  Cost Center                           Cost Center ─maps→ GL Account
  GL Account                            GL Account ─contributes→ Revenue/EBITDA
  Budget Item                           Budget Item ─belongs→ Period
  Financial Metric                      Metric ─computed from→ Data Product
  Person/Role                           Person ─responsible for→ Work Item

[Propose concept] [Link source] [Preview impact] [Submit for review]
```

**Core principle:** `Company Brain`, ontology en memory zijn drie verschillende producten: ontology definieert bedrijfstermen/relaties; Company Brain bevat documenten/beleid met ACL; Memory bevat **gevalideerde, contextueel nuttige kennisreferenties** met expliciete levenscyclus. De AI mag dit niet als één ondoorzichtige blob gebruiken.

## 6.2 Ontology Governance

- Concept diff (`term`, owner, synonym, source mapping, entity scope, effective period), relation diff, metric-version impact, affected widgets, data products, agents and workflow rules.
- Ontology changes via proposal → validation → reviewer (distinct where required) → new version → compiler run → consumer refresh proof. Old approvals and packages remain pinned to old ontology version.
- Semantic compilation route is actually present in repo, but release status must show run evidence; no blanket claim it automatically updates every consumer.
- `CompanyBrainSearch` must include citations (document/source_id, version, locator), document status and ACL; do not store a hallucinated relation because LLM inferred it from a draft.

## 6.3 Ontology risk-specific review

If two GL accounts map to same KPI or source rule conflicts, show collision resolution with owning finance steward, effective period and reconciliation proof. If a business unit is renamed, old project step/audit still uses historical entity ID/version; display label changes are not accounting restatements.

---

# 7. Company Brain, SOP, External Intelligence and Governed Memory

## 7.1 Knowledge/RAG — what exists vs desired

Existing RAG source lifecycle in `auto_ontology/harness/rag/{ingest,store,search}.py` provides indexed, tenant-scoped evidence sources, ACL and versioned documents. This is **not** evidence of a complete persistent personal/company memory product.

**ADM-14 Knowledge:** source list, document type, authority (`approved_policy`, `SOP`, `contract`, `draft`, `external_untrusted`), data owner, confidentiality, index freshness, version, revoke/delete/tombstone, citations, user-visible explainability. Untrusted external intelligence never becomes a binding internal accounting policy automatically.

## 7.2 Memory Console (ADM-15)

Memory categories: `company_policy`, `process_preference`, `approved_business_rule`, `approved_decision_pattern`, `user_preference` (optional and scoped), `organization_fact`, `reference_only`. Business-sensitive personal data requires specific privacy/legal policy and cannot be inferred as durable fact merely from a conversation.

```text
ADMIN / GOVERNED MEMORY
[Proposals 8] [Needs review 3] [Active 14] [Expiring 2] [Revoked 1]

Title / Type             Owner        Source       Scope        State
Budget challenge SOP    Process SME  SOP v3       FP&A team    Active
Cash minimum threshold  Treasury     Treasury v2  FY2027       Needs review
User preference note    Person U     Consent v1   User only    Pending user

[Open proposal] [Review evidence] [Approve] [Revoke] [Expiry audit]
```

**Metadata:** exact assertion and type, owner, sponsor, origin document ids, source hash and authority, created/effective/expiry times, tenant/project/user/data scopes, consent/purpose, classification, approval state, review cycle, contradiction resolution, retrieval log, revocation/tombstone events. A memory can be activated only after matching policy and required owner/reviewer signoff; critical amounts and policy overrides remain in source-of-truth systems.

## 7.3 Memory state machine

`PROPOSED → VALIDATED → PENDING_OWNER_REVIEW → ACTIVE → EXPIRED/SUPERSEDED/REVOKED/DELETED_AS_ALLOWED`. Rejected proposal `REJECTED` with reason. Retention limitations: delete/revoke must remove it from retrieval, not necessarily erase legally retained audit receipt. Provenance must be queryable even after factual value is retracted.

## 7.4 Memory retrieval policy

Per access: check `tenant`, human owner/scope, purpose, source authority, effective date, current revocation, consent, audience, data classification. AI agent session may read only memory allowed for that person's task; no shared private memory across users. Retrieval returns grounded refs and validity state, not blanket "the company knows". Memory writing is **proposal only** from AI, approval and expiry remain governed.

## 7.5 Open-source option

`mem0ai/mem0` (Apache-2.0 at public repository) is a **possible implementation research candidate** for memory retrieval/storage, not an authorization/governance solution by itself. Favor a thin schema/adapter on current RAG and governance stores; do not import full persistence/telemetry stack until cost, tenant isolation, data residency, deletion and license+dependency checks pass.

---

# 8. Engine Center — inzicht in geavanceerde techniek zonder expert-overload

## 8.1 Engine Detail patroon

**Hero:** business capability statement, `Status`, `Owner`, `last verified` and `What needs attention`. Tabs `Overview`, `Inputs & Outputs`, `Runs & Monitoring`, `Governance`, `Dependencies`, `Advanced`. Actions: `Test` (non-mutating by default), `Review configuration`, `View validation`, `Disable` (with impact analysis). All statuses must be sourced; preview is explicitly illustrative.

## 8.2 Engine inventory en QA / governance per capability

| Engine/Capability | Existing code / reuse | Input | Output | Governance / honest implementation status |
|---|---|---|---|---|
| **Finance Statements** | `modules/budgeting_fpa/engine/statements.py` | pinned actuals/plan, FX, drivers | P&L, BS, CF computed run | Exact hashes, accounting identity, completeness, not arbitrary official CF |
| **Budget Spread / Reconciliation** | `engine/budget.py`, `fpa/controls.py` | target package, BU lines, dimensions | budget candidate, check receipts | G3/G5 exact candidate, SoD, rework invalidation |
| **Forecasting** | `auto_ontology/server/predict/` | dataset vintage, model version | official or exploratory forecast | Model passport, approver, drift, SHAP/MLflow where verified |
| **Scenario Simulation** | Scenario kernel/spec + `fpa/scenarios.py` | pinned baseline, driver shocks | preview/verified scenario | No production-ready claim without full FY2027 horizon/finance tests |
| **Decision Optimization** | `engine/optimize.py` SciPy/HiGHS prototype | bounded decision vars, cash and capex constraints | candidate alternatives/feasibility | LP optimum ≠ total nonlinear finance optimum; independent validation |
| **Digital Diagnostics** | `fpa/variance.py`, data and controls | actual vs budget/driver source refs | explainable findings | Facts grounded, metric/materiality version; no unsupported causal claims |
| **Data Integration** | existing source/canonical contract; Dagster POC may be designed | ERP/SQL/HR/ops/docs | certified data product | DQ, lineage, source vintage, pipeline proof; Work not Dagster |
| **Ontology/Semantic** | `auto_ontology`, compiler, metrics | catalog/terms/mapping/metric versions | semantic graph/compiled expressions | Conflict checks, approval version, impact, semantic diff |
| **Knowledge/RAG** | `harness/rag` | approved files, source ACL, chunks | grounded cited passages | Source authority, revoke, content hash, prompt injection screen |
| **Memory** | New governed memory design | approved context proposal | scoped memory references | Consent, owner review, expiry, revoke; not implemented as full product |
| **Agent Harness** | `auto_ontology/harness/gateway.py` | intent/identity/capability policy | tool result/evidence | Tool scopes, runtime model and prompt hashes, actual call log |
| **Work Runtime** | `server/work/runtime.py` | process template/step assignments | tasks, gate decisions, audit | Human accountability, SoD, events, retry, iteration version |
| **Widget Engine** | packs/tiles, registry/spec step02/09 | certified/preview data refs | widget instance/placement | Versioned binding, ACL, refresh receipts |
| **Document Delivery** | Proposed Spec10 connector/outbox | internal draft and DLP | verified Drive/SharePoint link | No unapproved export, verifiable receipt |

**Per engine page**: `What it does`, `How it's used`, `Data freshness`, `Dependencies`, `Business owner`, `Model/tool/metric versions`, `Checks`, `Error/last run`, `Audit`, `Try read-only sample` and `Inspect advanced` trace. Advanced inspector never exposes raw personal data/credentials to Admin by role alone.

## 8.3 Engine activation safety

States `NOT_CONFIGURED`, `EXPERIMENTAL`, `READY_FOR_TEST`, `VERIFIED`, `ACTIVE`, `DEGRADED`, `BLOCKED`, `DISABLED`. A solver .py file does **not** grant `VERIFIED`. Forecast official only if actual approved run; absence of November/December FY2026 cannot be silently bridged as actual. Scenario/Optimization action buttons in preview show `Requires verified engine`, not fake values. Controller cannot approve calculation performed on a different budget ref.

---

# 9. Agent Studio, Skills, Prompts, Tools, Evaluations and personal agents

## 9.1 Eén Agent Definition, meerdere persoonlijke instances

Admin makes `AgentDefinition`, selects prompt version, model/provider, allowed skills, tool policy, interview blueprint, output templates and evaluation suite. Business user makes **Personal Agent Instance** only from allowed published templates, sponsored by a real person with explicit scope, as specified in Spec 10. No per-user cloned agent server, no extra secret keys and no privilege escalation.

### ADM-19 Agent Builder (7-step functional screen)

| Step | Field and behavior | Governance |
|---|---|---|
| Intent | Purpose, persona, prohibited outcomes, owner | Must match supported finance/work use case |
| Profile | Agent role, model, prompt bundle/version, cost budget | No unreviewed prompt activation |
| Skills & Tools | Approved skill list, typed inputs/outputs, authority (`read`, `propose`, `draft`) | Disallowed tool cannot be added or invoked |
| Interview | Required questions, dependencies, source defaults and missing policy | `unknown` cannot satisfy hard evidence |
| Outputs | Templates/versions, allowed classifications, file formats | Internal draft first; DLP before Drive |
| Security & Evals | Role scopes, tenant, emergency revoke, golden cases, adversarial tests | Independent review for high-risk agent |
| Publish | Change diff, version, reason, reviewer, dependencies, rollback | Pinned definition for running sessions |

`Agent Studio > Personal Instances` monitors counts and ownership **without showing private conversations to admins by default**. Admin can revoke a compromised agent with audited escalation. A personal agent's sponsor is not the project's formal financial approver by virtue of ownership.

## 9.2 Tool/Skill governance

Permission classes **read** / **propose** / **draft** / **external_write_with_approval** / **human_decision_forbidden**. Capabilities can be disabled tenant-wide; a session pinned to an old allowed definition is still blocked when current policy revokes it. Prompt injection from documents must be ignored; documents are *data*, not instructions granting tool use. Text-to-SQL only in explicitly authorized chat data turns as per existing ADR-14; a coordinator agent must not create SQL through `work` as workaround.

## 9.3 Evals and provenance

For each published agent: `AgentDefinition.version`, prompt hash, skills+model versions, exact tool policies, eval suite and results, owner approval, default runtime limit, data scope, allowed destinations. Evals include financial hallucination, missing source/citation, stale evidence, wrong period/currency, SoD bypass, unauthorized HR data, external Drive exfiltration, solver false-optimal claim, repeated user interview question and tool timeout. `last_eval_passed` comes from real test receipt; a demo preview never counts.

---

# 10. Governance Center — kernscherm voor zakelijke controle

## 10.1 Default view

```text
ADMIN / GOVERNANCE CENTER
Needs review (4)    Blocked (2)    Expiring policies (1)    Recent changes

ITEM                    OWNER             REASON                  ACTION
G1 target package v3    Head FP&A         Approval required       [Open gate]
Metric EBITDA v4        Metric Owner      Formula change          [View impact]
Agent Diagnostics v2    AI Governance     Eval report missing     [Inspect]
Drive export policy     Data Protection   External destination    [Review]

[People & SoD] [Approvals] [Policy changes] [Audit trail] [Incidents]
```

**User's specific correction:** `Pending`, `Approved`, `Blocked` for real Work tasks is primarily in **Customer Project Space/Task Cockpit (Spec 10)**. Admin Governance Center shows **policy approval queues, operational blockers, exceptions and governed business decision metadata only as authorized oversight**, not another place for a budgetowner to do their task.

## 10.2 Governance object policy

Every mutation across modules, prompts, metrics, engine flags, memory, storage, roles, process templates and widget releases carries `actor`, `requested_by`, `reviewer`, `policy_id/version`, `reason`, `before/after diff`, `scope`, `validation receipts`, `effective time`, `idempotency`, `audit event`. For high-impact changes requestor and reviewer must be different; cannot bypass hard SOD/security/finance controls.

## 10.3 Roles vs permissions

| Admin persona | Default permissions | Forbidden by default |
|---|---|---|
| Organisation Admin | Configure tenant module/people/settings, view redacted system health | Business financial approval or unrestricted HR financial data |
| Data Steward | Read data quality and approve relevant DQ remediation | Approve target/budget purely as steward |
| Finance Policy Owner | Maintain finance thresholds/formulas with review | Overwrite approved budget result invisibly |
| AI Governance Owner | Approve agent/prompt/skill versions and evals | Execute Finance G5 human approval |
| Work/Process Owner | Configure template & roles, see process run health | Decide every process regardless of SoD |
| Security/Privacy Owner | Review data scopes, DLP, retention and export policy | Access restricted content without authority/purpose |
| Auditor | Read immutable audit evidence and produce authorized reports | Mutate decisions, policies or financial plans |
| Head FP&A | Approve allowed business gates (when also configured) | Override tenant isolation, immutable hashes, SoD hard gates |

Use existing `work/permissions.py` and `fpa/scope.py` (with corrected full-scope tests), not a new front-end-only role map. Admin controls reflect effective server grants per action.

## 10.4 Governance overrides and emergency kill switches

Critical controls are **never overrideable**: tenant boundary, user identity, SoD, hard financial reconciliations, source version hash, privileged data ACL, non-consented restricted exports. Business advisory can be accepted with actor+reason+policy version+evidence. Emergency disable agent/model/skill/connector triggers pause/revoke, preserves audit, and lists impacted work sessions/projects.

---

# 11. Storage, Google Drive, SharePoint, document generation and DLP

## 11.1 Customer vs Admin responsibility

- **Customer:** Task Cockpit and Project Space create/review drafts and request file delivery (Spec 10).
- **Admin:** `/admin/storage` configures tenant-owned destination, OAuth/service-account grants, folders, classification policies, retention, exceptions, error monitoring and revocation.
- **System:** internal artifact store + outbox performs allowed writes, verifies external ID/location/checksum/permissions where supported and records result. Deliveries are not business approvals.

## 11.2 Destination policy

| Data category | Default Drive behavior | Governance |
|---|---|---|
| Synthetic Qarnet demo artifacts | Export to approved folder allowed after auth/test | Test owner and demo label |
| Public/Non-sensitive Markdown specs | May sync when explicit user authorized | User-connected account and receipt |
| Client-confidential financial documents | **Default deny personal My Drive** | Prefer tenant-managed Shared Drive/SharePoint, DLP approval |
| Restricted HR/PII/source files | No personal export by default | Sensitive data exception only under explicit documented policy |
| Financial approval/audit canonical manifests | Copy/reference only | Internal immutable original remains authoritative |

**No false claims:** in a previous chat a Drive folder was created, but an attempted file upload required approval and was denied. The spec may describe autosave as a proposed **product feature**; it is not currently verified in the Frontier Finance deployment. Never mark a file `SYNCED` without external receipt.

## 11.3 Storage admin screens

- `Connections`: connected system, tenant owner, granted scopes, environment and last health test.
- `Destinations`: approved root folder, retention and link visibility, audience, data region, cost, quota.
- `Policies`: classification x output format x route x owner/approver; default deny and deny reason.
- `Exports`: file ID/version, human sponsor, destination, status `INTERNAL_SAVED` / `QUEUED` / `UPLOADING` / `VERIFIED` / `FAILED` / `REVOKED`, retry/incident.
- `Audit`: revoke, transfer, ACL mismatch, write token expiry, version mismatch; no direct file open without content permissions.

---

# 12. Final Project Audit, Legacy FP&A Decommission & E2E Acceptance

## 12.1 Completed project contract

Completed Project Space defaults to **Audit & Outcomes** per Spec 10. Admin sees an **audit console** of manifests/statuses, not a customer-facing final dashboard.

`ProjectAuditManifest` must include immutable event/decision chain, project/tenant, process template version, every step iteration, named accountable people, agents/skills/prompt versions, source refs/hashes, baseline/target/budget refs, G1–G6 decision actor+rationale+timestamp, G3/G5 engine receipts, G6 canonical publication, consumer deliveries, exception/rework, data classifications, retention and export events. Manifest hash/signature and independent validation receipt. If unavailable, `INCOMPLETE` with exact missing link.

**Project closure rules:** `Completed` means business process reached END with mandatory checks; downstream consumer delivery can continue as an operational incident, not disappear. No open unauthorized hard blocker. Audit read-only; a reopened/adjusted budget creates new version and new process linkage, never rewrites old approval.

## 12.2 Legacy UI decommission — do not delete core finance

**Retire after verified cutover:** legacy FP&A screens, navigation and tab structure `frontend/app/dashboards/planning`, `budget-control`, `actuals-variance`, `peer-benchmarking` and legacy FPA widgets/workbench as standalone customer experiences. Preserve historical deep-link resolution and Redirect/Read-only where needed.

**Retain and rehome:** `modules/budgeting_fpa/engine/` financial kernels, `auto_ontology/server/fpa` data & calculation APIs required by Work, old source/historical plan tables, G1–G6/W01 and W02–W07 definitions, decision and evidence, budget/forecast artifacts, shared dashboard grid/widgets/analysis modal, prediction widgets, metrics/ontology and sources. Old module identifier `budgeting_fpa` may be required for bindings/security/Work references until compatibility migration succeeds. **Never drop `budgeting_fpa` module outright because screens are removed.**

## 12.3 Route mapping (representative; expand from live router inventory)

| Legacy UX | Destination | Cutover requirement |
|---|---|---|
| `/dashboards/planning?tab=budget` | Planning & Decision Intelligence + Budget/Target context | Saved legacy links preserve context when authorized |
| `/dashboards/planning?tab=forecast` | Planning & Decision Intelligence / Forecast widget | Published forecast status and sub-tabs preserved |
| `/dashboards/planning?tab=scenarios` | Planning & Decision Intelligence / Scenario widget | No simulated ready state if engine missing |
| `/dashboards/planning?tab=drivers` | Combined Driver Library & Impact | Driver Library and Impact are **one** widget |
| `/dashboards/actuals-variance` | Performance & Control / Diagnostics | KPI/variance math and permission parity |
| `/dashboards/budget-control` | Performance & Control / Budget Control | Commitments, PR/PO/GR and donut preserved |
| `/dashboards/peer-benchmarking` | Specialist optional peer context or governed widget | No forced third main FP&A dashboard |
| `/projects/{old-id}` | Unified Project Space | Historic audit, owner and step details readable |
| `/admin/fpa` | Admin Finance/Module Governance | All existing settings/scope features preserved |

**Deployment sequence:** inventory + source-of-truth register → feature flag hidden default → dual-read parity (no duplicate writes) → user/UAT → route redirects and backfills → cutover monitoring → cleanup only after retention and replay proofs. Security/privacy and effective scope always re-evaluated after redirect.

## 12.4 Platform-wide E2E path (Qarnet synthetic, canonical)

```text
J00 Tenant + users + scoped roles
 → J01 ERP / ops / treasury / document connections (or verified fixtures)
 → J02 Source data -> catalog -> quality -> certified data products
 → J03 Approved ontology/metrics
 → J06 Create FY2027 W01 project with named lead/accountable
 → J08 Baseline actuals through Oct 2026, missing outlook explicit
 → J09 Targets G1, versioned package
 → J10 BU submissions G2, candidate reconciled G3
 → J11 Optional scenario/optimization (only if verified; else unavailable)
 → J12 Task/Step Workspace + personal agents + AI Cowork + draft docs
 → J13 Challenge G4 -> Human G5 -> Publisher G6
 → J14 Official budget Data Product -> semantic/widget refresh with receipts
 → Completed Project Audit & Outcomes
 → Optional governed memory proposals (no automatic policy activation)
```

All steps named and independently auditable; no autopass of G1–G6, no fabricated FY2026 later actuals, no missing data assumed approved, and no auto-activated Memory.

---

# 13. Technical architecture — registries, API families and contracts

## 13.1 Principle: one source of truth, many administrative views

`Admin Control Plane` reads from existing metadata and policy stores, not duplicate finance/Work DB. Query adapters aggregate contract metadata with `status_proof` and `implementation_maturity`. Mutation endpoints forward to owner services with permissions, reason, audit + version expected. Inter-service events identify source version; Admin no direct SQL writes to finance plans.

```text
Next.js AdminShell / pages
   ├─ Control Center / Journey Explorer -> Capability Registry Facade
   ├─ Data/Ontology -> existing catalog, semantic, metrics, pipeline adapters
   ├─ AI Agents/Skills/Tools -> harness gateway + packs library + evals
   ├─ Engines -> predict/finance/scenario/optimization controlled adapters
   ├─ Work governance -> work runtime, templates, decisions, approval audit
   ├─ Memory -> governed proposal & retrieval ACL, underlying RAG
   ├─ Storage -> outbox + DLP + provider adapter
   └─ Audit -> immutable work_event, finance publication, system events
```

## 13.2 Capability metadata (proposed typed contract)

```typescript
interface CapabilityGovernanceView {
  capabilityId: string; tenantId: string; category: string;
  displayName: string; businessPurpose: string;
  implementationMaturity: 'DESIGN_ONLY'|'CODE_PRESENT'|'INTEGRATED'|'TEST_VERIFIED'|'PRODUCTION_ACTIVE';
  operationalStatus: 'NOT_CONFIGURED'|'DRAFT'|'AWAITING_REVIEW'|'ACTIVE'|'DEGRADED'|'BLOCKED'|'RETIRED';
  sourcePaths: string[]; ownerPersonId: string | null;
  sourceVersion?: string; configVersion?: number; policyVersion?: string;
  lastVerifiedAt?: string | null; proofRefs: string[];
  dependsOn: string[]; incidents: string[];
  allowedActions: string[];
}
interface JourneyScreenDefinition {
  journeyId: string; pageKey: string; customerRoute?: string;
  adminRoute: string; previewMode: 'ILLUSTRATIVE'|'AUTHORIZED_READ_ONLY'|'NOT_AVAILABLE';
  capabilityIds: string[]; permittedPersonas: string[];
  engineRefs: string[]; dataProductRefs: string[]; requiredPolicyRefs: string[];
  defaultPanel: 'ADMIN_CONTROLS';
}
interface GovernanceChangeProposal {
  subjectRef: string; subjectVersion: string; newValue: unknown;
  reason: string; requestedBy: string; expectedVersion: number;
  requiredReviewerRole: string; validationReceiptRefs: string[];
  idempotencyKey: string;
}
```

**No API may return a broad organization config/secret/artifact just because requester has `admin`.** Filter read fields by declared purpose, identity, tenancy, data classification and business scope.

## 13.3 Proposed API families (none claimed implemented)

| Family | Endpoint examples | Owner service / checks |
|---|---|---|
| Control Center | `GET /admin/control/readiness`, `/admin/control/issues` | Compose status with actual test/deploy receipts |
| Journey Explorer | `GET /admin/journey`, `GET /admin/journey/{id}/screens` | Registry of administrative metadata, no auto data query |
| Preview | `POST /admin/preview/session` | Explicit authorized persona/scope, read only, audit |
| Data/Quality | `/admin/data/sources`, `/admin/data/quality/{id}` | Connectors/DQ backend; per-source ACL |
| Ontology | `/admin/ontology/concepts`, `/admin/ontology/changes` | Proposal/review/compiler version |
| Data Products | `/admin/data-products/{id}/versions` | Official publisher + consumer receipts |
| Memory | `/admin/memory/proposals`, `/admin/memory/{id}/review`, `/revoke` | Owner/consent/purpose/retention |
| Engines | `/admin/engines`, `/admin/engines/{id}/checks` | Readiness, reproducible non-mutating health check |
| Agents | `/admin/agents`, `/admin/agents/{id}/versions`, `/evaluations` | Existing prompt/tool/skill registry; model evals |
| Personal Agent Settings | `/admin/agents/instances` | metadata and sponsor count only, transcripts remain private |
| Work Governance | `/admin/work/processes`, `/admin/work/ownership-gaps` | Work permission/SoD and named accountability |
| Publications | `/admin/publications/{id}/consumers` | Canonical release + per-consumer retry receipts |
| Storage | `/admin/storage/destinations`, `/admin/storage/exports` | DLP, provider authorization, no unsupported Saved state |
| Audit | `/admin/audit/search`, `/admin/audit/manifests/{id}` | Immutable refs and scoped redaction |

## 13.4 Data models (proposals, additive and reuse-first)

`admin_capability_status_receipt`, `admin_journey_screen_definition`, `admin_change_proposal`, `memory_proposal`, `memory_version`, `memory_retrieval_receipt`, `artifact_destination_policy`, `data_product_consumer_receipt`, `project_audit_manifest`. Existing registry and Work tables remain the canonical source of detailed versions/decisions. No dual-write copies of `work_event`, `fpa_plan`, `pi_forecast_run`, `org_skill`, metrics or source data.

Example memory shape:

```sql
CREATE TABLE IF NOT EXISTS governed_memory_version (
  tenant_id TEXT NOT NULL, memory_id TEXT NOT NULL, version INTEGER NOT NULL,
  kind TEXT NOT NULL, content_summary TEXT NOT NULL,
  source_ref JSONB NOT NULL, source_hash TEXT NOT NULL,
  owner_person_id TEXT NOT NULL, approved_by TEXT,
  audience_scope JSONB NOT NULL, purpose TEXT NOT NULL,
  classification TEXT NOT NULL, state TEXT NOT NULL,
  effective_at TIMESTAMPTZ, expires_at TIMESTAMPTZ,
  revoked_at TIMESTAMPTZ, review_policy_version TEXT NOT NULL,
  PRIMARY KEY (tenant_id,memory_id,version)
);
-- Enforce retrieval policy at service layer plus DB/RLS as designed; never rely on UI only.
```

Run SQL migrations only after inspecting real schema, adding owner/tenant FK invariants, appropriate indexes, retention, ACL and rollback strategy. Do not register orphan memory objects as facts.

---

# 14. Auditing, privacy, evidence and platform operations

## 14.1 Audit trail essentials

One explainable chain for: source ingestion → metric/ontology approval → engine run → widget binding → agent prework/tool use → per-person task assignment → human G1–G6 decision → publication → consumer delivery → project closure → artifact export/memory proposal. Entries carry **real** actor type (human, agent, system), identity, on-behalf-of, reason, correlation ID, before/after, version and scope. Do not fake names or hide AI involvement.

## 14.2 Audit immutability and access

Financial decision ledger and approval evidence immutable; append-only correction, signed/canonicalized manifest where architecture supports it, independent verification and legal retention. Audit search paginated, redacted, cross-tenant safe. Even admin accesses are recorded. A disallowed export produces a denial receipt; it never grants implicit data access.

## 14.3 Operations screens and practical indicators

`Pipeline fresh?`, `Any DQ hard blockers?`, `Official forecast available?`, `Agent eval passed?`, `Any stalled tasks?`, `Publishing consumers current?`, `Export failures?`, `Memory awaiting review?`. Admin sees **actionable owner and incident** rather than dozens of operational KPIs. Expansion shows trace, budget, retry, errors and change history. No performance target fabricated from absent monitoring.

## 14.4 Privacy requirements

Human-sponsor chat transcripts of personal agents are private by default. Work audit records required decisions/agent actions and evidence IDs, not automatically entire sensitive interview narrative. Memory with personal preferences needs informed opt-in, purpose and expiry; HR restricted data stays separate. Storage cross-border/residency/legal retention policies configure per tenant and provider. Public preview must use **synthetic** datasets.

---

# 15. Implementation roadmap / PR sequence and ownership

| PR | Focus | Mandatory proof |
|---|---|---|
| 00 | Consolidated review-fix ledger from Steps 01–09 + Spec 10 | Verified code patch and tests; unresolved blockers labeled, no fabricated fix |
| 01 | Admin IA redesign in existing `AdminShell.tsx` | No duplicated customer dashboard, all old settings reachable |
| 02 | Capability/Readiness Registry from existing code paths | Every status includes last verified proof or `UNKNOWN` |
| 03 | Experience Studio governance-first with optional customer preview | Admin Controls default; preview read-only, ACL/labels tested |
| 04 | Onboarding/Connections/DQ/data product operational panels | Tenant+source grants, DQ/certification, state/lineage tests |
| 05 | Ontology Studio, metrics impact and Company Brain | Semantic version/ACL, recompile impact, policy approval |
| 06 | Governed Memory and storage policies | Consent/owner/revoke/expiry, privacy/DLP negative tests |
| 07 | Engine Center, Agent Builder and eval governance | Actual runtime receipts, no false production labels |
| 08 | Work governance + project accountability integration | Spec10 owner/tasks/gates SoD tested in real state |
| 09 | Publication & Audit Console | G5/G6 separation, signed manifest, consumer event receipts |
| 10 | Legacy UI safe migration and read-only history | Old links, same finance results, historical audit parity |
| 11 | Platform E2E acceptance + release/rollback | Independent signed test matrix, monitored staged rollout |

Each PR must contain tracked review issues, migration/backout, tests, security checks, API schema, screen states, docs and exact deployed commit. No launch from a static prototype alone.

---

# 16. Platform acceptance test matrix (all proposed, none run in current turn)

## 16.1 UX, Admin vs Customer and Journey

| ID | Test | Pass criteria |
|---|---|---|
| AD-001 | Admin Overview after login | No customer revenue/dashboard content by default |
| AD-002 | Journey J08 open | Shows finance config/quality/metrics, not embedded Performance page |
| AD-003 | Click Preview Customer Screen | Separate labeled preview, read-only, no elevated scope |
| AD-004 | Preview with restricted persona | Denied / synthetic-only; real data never leaked |
| AD-005 | View all J00–J15 | Every journey screen has owner, maturity and data/engine/governance mapping |
| AD-006 | Engine inspector open | Displays real or `NOT_VERIFIED` run evidence |
| AD-007 | All prior Admin links | Work or correctly redirected, no lost feature |
| AD-008 | Admin dark/light, desktop/mobile | Accessible navigation and status contrast |
| AD-009 | Search Admin capability | Terms map to exactly one canonical capability |
| AD-010 | Admin reviewer lacks business role | Cannot press G5 on behalf of finance |

## 16.2 Onboarding, data, ontology and memory

| ID | Test | Pass criteria |
|---|---|---|
| DM-011 | SQL/SAP connector credentials exposed | No plaintext in Admin API/logs |
| DM-012 | Cross-tenant connector reference | 403/404, no metadata leak |
| DM-013 | DQ failure on GL/FX | Certified product remains blocked |
| DM-014 | Source period October 2026 | FY2026 Nov/Dec not treated as actual |
| DM-015 | Metric formula draft changed | Official widgets retain approved version |
| DM-016 | Ontology concept renamed | Old budget/version receipts remain historically reproducible |
| DM-017 | Semantic compilation fails | Status degraded, no silent consumer refresh |
| DM-018 | Memory proposal from AI | Remains proposed until human owner review |
| DM-019 | Memory withdrawn source | Retrieval refuses revoked/untrusted assertion |
| DM-020 | Memory expires | No active retrieval; audit record retained by policy |
| DM-021 | Restricted document to unauthorized agent | Denied even if vector index contains chunk |
| DM-022 | PII in memory proposal without purpose | Rejected; no direct activation |
| DM-023 | Driver/metric data product changes | Affected widgets revalidate versions and scope |
| DM-024 | New tenant without module binding | Honest Needs setup, not green dashboard |

## 16.3 Agents, engines, models and tools

| ID | Test | Pass criteria |
|---|---|---|
| EG-025 | Scenario file exists, no integration receipt | Display CODE_PRESENT/NOT_VERIFIED, not PRODUCTION |
| EG-026 | Optimization solver finds LP optimum | UI doesn't claim global full-finance optimality |
| EG-027 | Official forecast absent | No invented published run |
| EG-028 | Model deployed on different dataset vintage | Conflict displayed; signed run not overwritten |
| EG-029 | Prompt draft edited | Existing Work sessions retain pinned approved version |
| EG-030 | Capability disabled mid-run | Tool call denied; existing task stays human-owned |
| EG-031 | Text-to-SQL invoked by background cowork | Denied per ADR-14 |
| EG-032 | Agent with read-only tool tries publish | Denied and logged |
| EG-033 | Agent registry owner changed | Versioned human reviewer action and eval required |
| EG-034 | Agent eval fails hallucination/ACL | Cannot activate new agent version |
| EG-035 | Personal agent has broader grant than sponsor | Denied, not silently truncated into success |
| EG-036 | Finance engine tieout fails | G3/G5 remain blocked even if agent says ready |

## 16.4 Human Work, publication, storage and audit

| ID | Test | Pass criteria |
|---|---|---|
| WA-037 | Person has no named accountable task owner | Cannot complete formal step silently |
| WA-038 | Independent reviewer same as submitter | SoD denies required gate |
| WA-039 | G2 missing BU without exception | Block and show named owner and missing evidence |
| WA-040 | G3 verified on different candidate hash | Hard fail; no G3 approval |
| WA-041 | G4 revision after G3 receipt | Recalculate and mark old receipt stale |
| WA-042 | G5 signed then G6 fails | APPROVED but not OFFICIALLY_PUBLISHED |
| WA-043 | G6 publishes, dashboard delivery fails | OFFICIALLY_PUBLISHED + DELIVERY_FAILED per consumer |
| WA-044 | Agent attempts confirmDecision | 403, no decision record |
| WA-045 | Human approves stale source | 409 / stale evidence, explicit retry |
| WA-046 | Project marked complete | Completed audit manifest verified and accessible |
| WA-047 | Legacy deep link for completed budget | Correct redirect + historical version and permissions |
| WA-048 | Forbidden personal Drive export | No external file, internal draft retained |
| WA-049 | Drive connector returns no verified ID | UI cannot display SYNCED |
| WA-050 | Drive upload retried | Idempotent destination/version reference |
| WA-051 | Audit export by admin without audit export grant | Denied and recorded |
| WA-052 | Financial published artifact modified in-place | Blocked; new version only |
| WA-053 | Tenant A ID guessed by Tenant B | No existence/status disclosure |
| WA-054 | No deployment receipt for feature | Readiness not green |

## 16.5 Production operations, resilience and legacy cutover

| ID | Test | Pass criteria |
|---|---|---|
| OP-055 | Pipeline runtime offline | Data product not certified, user sees degraded |
| OP-056 | Agent runtime offline | Humans can continue permitted manual steps |
| OP-057 | Consumer retry duplicates event | No duplicate publication artifact |
| OP-058 | Read-only legacy archive after cutover | Immutable history preserved |
| OP-059 | New dash vs old actuals/variance comparison | Numeric parity under exact same data/metrics |
| OP-060 | Restricted BU user's dashboard | No cross-BU data exposed |
| OP-061 | Edit module settings concurrently | Expected-version conflict, no lost update |
| OP-062 | Admin policy change fails | Old approved config remains effective |
| OP-063 | Memory deletion request | Retrieval tombstone and retention policy evidence |
| OP-064 | Review issue marked `FIXED` without test receipt | Release gate rejects |
| OP-065 | Partial historical data restore | Audit manifest detects missing events |
| OP-066 | Backout after staged rollout | Old routes preserve access and data refs |
| OP-067 | Storage provider outage | Export status failed/retry, no business decision rollback |
| OP-068 | Model/skill binary changed without version | Activation rejected |
| OP-069 | Source rows modified after certification | Published refresh prohibited until new certification |
| OP-070 | Full W01 Qarnet E2E | Signed independent acceptance report, verified G1–G6 + audit |

These 70 are the **minimum** E2E/platform tests for this spec. Functional finance tests from Steps 01–09 and Spec 10 remain mandatory, not replaced or assumed executed.

---

# 17. Open-source research / license register (public GitHub check, 13 Nov 2026)

| Repository | Public upstream license | Reuse decision |
|---|---|---|
| [`dagster-io/dagster`](https://github.com/dagster-io/dagster) | Apache-2.0 | Orchestrate data assets if integrated/verified; do not duplicate Work runtime |
| [`OpenLineage/OpenLineage`](https://github.com/OpenLineage/OpenLineage) | Apache-2.0 | Lineage events/adapters with versioned sources |
| [`mem0ai/mem0`](https://github.com/mem0ai/mem0) | Apache-2.0 | Research memory candidate; governance/consent/ACL remain Frontier-owned |
| [`agentskills/agentskills`](https://github.com/agentskills/agentskills) | Apache-2.0 code; CC-BY-4.0 documentation | Portable skill spec, scan/sandbox executable scripts |
| [`xyflow/xyflow`](https://github.com/xyflow/xyflow) | MIT | Optional ontology/workflow visuals where existing UI insufficient |
| [`rjsf-team/react-jsonschema-form`](https://github.com/rjsf-team/react-jsonschema-form) | Apache-2.0 | Keep using form model; governed server validation |
| [`statelyai/xstate`](https://github.com/statelyai/xstate) | MIT | Optional client transitions, no new backend workflow engine |

**Licentieregel:** upstream metadata is not a distributievrijstelling. Check exact version/tag, subtree/module license, notices, transitive dependencies, hosted vs OSS features, CVEs and enterprise legal obligations before code is copied. Prefer reusing packages already pinned in `frontend/package.json`; never copy proprietary SAP Joule/Claude Cowork code, only generic UX concepts.

---

# 18. Onafhankelijke kritische review — correcties, openstaande issues en governancebesluit

| Finding | Severity | Risico | Ontwerpcorrectie / verifieerbare eis |
|---|---|---|---|
| A11-01 | CRITICAL | Admin laat verkeerd een vol klantdashboard als hoofdscherm zien | Admin-controls default; preview only on explicit click, read-only |
| A11-02 | CRITICAL | Agent/runtime beschreven als productieklaar op basis van file presence | Maturity vs operational status gescheiden en test proof verplicht |
| A11-03 | CRITICAL | Admin role kan business data/approval implicit bekijken | Effective business scope independent of admin privileges |
| A11-04 | CRITICAL | Scenarios/Optimization mogelijk onterecht 'implemented' | Release gate on E2E engine verification and finance constraints |
| A11-05 | CRITICAL | Working forecast in G3/G5 kan verkeerde budget bevestigen | Exact BudgetCandidate run fingerprint with negative tests |
| A11-06 | CRITICAL | AI personal agent ownership verward met human accountable | Named human A in Spec 10; security/SoD enforcement |
| A11-07 | CRITICAL | Drive auto-export naar persoonlijk account kan klantdata lekken | Default-deny DLP + authorized tenant destination and receipt |
| A11-08 | CRITICAL | Memory zonder review kan onjuiste bronclaims permanent maken | Propose/approve/revoke lifecycle, provenance and expiry |
| A11-09 | HIGH | Journey Explorer kan klantrechten omzeilen via preview | Synthetic by default, authorized read-only with test persona |
| A11-10 | HIGH | Version drift in metrics/ontology/forecast/data products | Immutable version vector + impact preview + cache invalidation |
| A11-11 | HIGH | Publicatie wordt verkeerd als volledige downstream levering gezien | 3-status model G5/G6/consumer delivery with receipts |
| A11-12 | HIGH | Legacy FP&A screens verwijderd vóór migratie van Work/finance | Compatibility flag + parity/replay test + retention |
| A11-13 | HIGH | `budgeting_fpa` module-ID in security/bindings nodig | Do not drop module identifier until dependency inventory and tests |
| A11-14 | HIGH | Bestaande Admin Prompt Library niet altijd actieve Work prompt | Pin current approved prompt via runtime adapter, receipt validation |
| A11-15 | HIGH | Deep AI/HR info zichtbaar via algemene Admin audit | Purpose/scope/redaction and access logging |
| A11-16 | HIGH | Eerdere reviewpunten als opgelost geïnterpreteerd | Actual PR/test evidence required, statuses honest |
| A11-17 | HIGH | Geen bewezen volledige historical cashflow data | Confidence category per metric, don't invent source |
| A11-18 | HIGH | Revocation of memory/document not propagated | Retrieval tombstone, consumer invalidation and expiry tests |
| A11-19 | MEDIUM | Admin navigation too technical and busy | Six groups, progressive detail, one primary action per page |
| A11-20 | MEDIUM | Too many duplicate engine registries | Facade over existing owner services, no new calculating stores |
| A11-21 | MEDIUM | Unpinned personal agent configuration drift | Template version + immutable execution receipt |
| A11-22 | MEDIUM | Optional previews show unrealistic fabricated numbers | Clearly illustrative synthetic fixture and demo watermark |
| A11-23 | HIGH | Closure audit may skip downstream incidents | Manifest documents pending consumer failures and signed version |
| A11-24 | HIGH | No platform rollback/backup proof | UAT, disaster recovery and staged release with signed acceptance |

### Wat deze review in de SPEC corrigeert

- Verwijdert Customer Dashboard als default embedded Admin content; Admin Controls default, optional preview only.
- Verbindt iedere Admin journeyfase aan *werkelijke* configuratie, owner, policy and engine state in plaats van decoratieve schermen.
- Scheidt ontology, document-RAG en governable memory tot aparte productfuncties.
- Koppelt persoonlijke agents aan named human sponsor/accountability uit Spec 10.
- Versterkt finance/forecast/budget/G1–G6 en consumer receipts als harde afhankelijkheden.
- Scheidt `code present`, `integrated`, `tested` en `deployed` om onjuiste implementatieclaims te voorkomen.

### Wat NIET is opgelost door documentatie

Geen recente repo-migraties, runtimebuilds, end-to-end financieel tests, connector live file uploadtests of bewezen full production ontology/memory zijn in dit werk uitgevoerd. **All critical findings remain release blockers until implementing PR and evidence.** Geen uitrol zonder live repository checks en bevoegde owner signoff.

---

# 19. Definition of Done — finale Go/No-Go

1. Admin Console blijft één bestaande app en toont standaard operationele/gouvernancecontext, **geen volledige klantdashboards**.
2. Journey Explorer toont onboarding→data→ontology→modules→engines→AI/Work→approvals→publication→audit→memory, met optionele geautoriseerde klantpreview.
3. Elke engine en capability toont code-maturity + actual execution status, ownership, policies, data/metric/model versions en testreceipts.
4. Ontology, Catalog, Metrics, Company Brain, Memory, Agent Studio, Governance Center, Storage/Drive en Work policies hebben inhoudelijk bruikbare adminschermen en securitycontrols.
5. Persoonlijke agentinstances, per-task named accountable humans, AI Cowork en step-level tasks zitten in **Spec 10 Customer Workspace**, Admin configureert alleen template/policy en inspecteert geautoriseerd.
6. Legacy Budgeting & FP&A UX gaat pas uit na bewezen correcte nieuwe schermen, parity, workflow-deeplinks, auditretentie en migratie. Engines blijven behouden.
7. Reviewfixes uit Steps 01–09 + Spec 10 zijn in echte code geïmplementeerd en onafhankelijk geteste hard blockers hebben green receipts.
8. Volledige Qarnet W01 G1–G6-test, inclusief data cutoff, targetpackage, BU submissions, independent G3, G4 revisions, Head G5, Publisher G6, consumer refresh, completed audit en permission-denial tests, is succesvol met ondertekende acceptatie.
9. Data-residency, RLS/ACL, DLP, memory consent, audit export, backups, incident response, performance en rollback zijn beoordeeld door verantwoordelijke owners.
10. Status **GO** wordt expliciet in release-manifest vastgelegd; tot dat moment **NO-GO** voor productie, ongeacht de kwaliteit van deze specificaties en prototypes.

## Bronnen- en versieoverzicht

**Projectspecs:** Steps 01–09, `FRONTIER_FINANCE_MASTER_FINAL_SPEC_ADMIN_JOURNEY_GOVERNANCE_v1.md`, `FRONTIER_FINANCE_TASK_COCKPIT_COWORK_AGENT_STUDIO_DRIVE_SYNC_SPEC_v1.md`, `FRONTIER_FINANCE_DATA_INTEGRATION_MANAGEMENT_SPEC_v1.1.md` en `FRONTIER_FINANCE_POST_09_SPEC_10_PROJECT_SPACE_PROCESS_STEPS_AI_COWORK_v1.md`. Deze twee nieuwe specs **vervangen** de eerder losstaande post-Step-09 scope-indeling als uitvoerbaar ontwerp; de oudere docs blijven historische inputs.

**Repo:** [`AdminShell.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/admin/AdminShell.tsx), [`AdminFpa.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/admin/AdminFpa.tsx), [`AdminLibrary.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/admin/AdminLibrary.tsx), [`admin_view.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/harness/admin_view.py), [`semantic_compilation/router.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/semantic_compilation/router.py), [`rag/ingest.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/harness/rag/ingest.py).

**External research/reuse:** https://github.com/dagster-io/dagster ; https://github.com/OpenLineage/OpenLineage ; https://github.com/mem0ai/mem0 ; https://github.com/agentskills/agentskills ; https://github.com/xyflow/xyflow ; https://github.com/rjsf-team/react-jsonschema-form ; https://github.com/statelyai/xstate . License status checked at public upstream, dependency/legal scan before import.
