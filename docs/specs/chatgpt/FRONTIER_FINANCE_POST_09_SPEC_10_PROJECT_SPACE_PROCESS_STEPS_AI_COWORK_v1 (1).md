# FRONTIER FINANCE — POST-STEP-09 SPEC 10
## Project Space, Process-Step Workspaces, Human Accountability, Personal AI Cowork, Tasks & Artifacts

**Status:** implementatiespecificatie, kritisch gereviewd, **NIET geïmplementeerd / NIET productie-vrijgegeven**  
**Datum:** 13 november 2026  
**Repo-basis:** [`ayoubse/Agentic-AI-over-BI`](https://github.com/ayoubse/Agentic-AI-over-BI), `main` commit `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f` (read-only gecontroleerd)  
**Eigenaarschap:** Frontier Finance Product / Work & FP&A / AI Governance / Security.  
**Relatie:** volgt op Steps 01–09, Scenario Simulation en Decision Optimization. **Samen met Spec 11 vormt dit de volledige en enige aanvullende specificatieset na Stap 9.**

> **Design decision** — Bewaar het bestaande Project Overview. Maak vervolgens iedere processtap tot een volwaardige, apart navigeerbare werkruimte met alle relevante informatie, zelf te creëren en toe te wijzen taken, persoonlijke AI-assistenten, berekeningen, artefacten, openstaande besluiten en goedkeuringen. Een **mens is altijd individueel accountable** voor een taak, deliverable en formele beslissing. Agents kunnen uitvoeren en adviseren, niet zelf budgetgates aftekenen.

---

# 0. Eerst de review, dan de bouw — nul claims over afgeronde fixes

## 0.1 Huidige stand, geverifieerd in repository

| Bestaand / bevestigd in code | Uit te breiden / nog niet bewezen |
|---|---|
| `frontend/components/work/Projects.tsx`: lijst, project- en procespagina | Interactieve werkruimte met volledige inhoud voor iedere processtap |
| `frontend/components/work/Stages.tsx`: processtappen met states en gate-reviewmarkeringen | Klikbare stapnavigatie, step-level deliverables, task ownership en details |
| `frontend/components/work/WorkBoard.tsx`: lanes voor agent voorbereidt / gebruiker / collega / afgerond | Per-project/per-step task board, taakcreatie, toewijzing, echte pending-approval-inbox |
| `frontend/components/work/Cockpit.tsx`, `WorkFocus.tsx`: keuzekaarten, evidence, human confirm | Langlopende collaboratieve AI-werksessie ná optieselectie |
| `frontend/components/work/Sidekick.tsx`: evidence-gegronde taskchat | Gestructureerd interview, skills, werkplan, tools en deliverables |
| `auto_ontology/server/work/runtime.py`: gepinde proces-template, step instances, outbox, eventregistratie | Parallelle BU-taken en robuuste step-level work orchestration |
| `work/prework.py`: Agent prework, evidence, opties, grounding | Op persoon & taak toegespitste agentprofielen, versies, progress/status |
| `work/decisions.py`: human decision, rationale, SoD, gates, immutable evidence manifest | Session-artifacts expliciet aan beslissing koppelen; UI-approvalstatus per stap |
| `modules/budgeting_fpa/processes/W01_annual_budget.yaml`: W01 G1–G6 | Target Package-G1, G2 BU-coverage, G3 budgetversie en G4–G6 exact gecontroleerd — niet bewezen uitgevoerd |
| `fpa` finance- en `predict`-forecastkern, legacy dashboards | End-to-end finance/forecast/scenario/optimization productactivering nog te bewijzen |

**NIET aannemen:** dat de eerdere reviewpunten zijn opgelost, dat officiële FY2026 outlook bestaat, of dat scenario/optimalisatie productierijp zijn. Main staat nog op bovengenoemde commit. Geen repositorytests zijn tijdens dit ontwerp uitgevoerd.

## 0.2 Verplichte reparaties vóór brede activering

**P0:** (1) exacte entity/BU/cost-center scope per taak en lezer; (2) individueel accountable owner en geldige reassign-transactie; (3) geen self-approval of SoD-bypass; (4) G3/G5 controles op *exacte budgetkandidaat* i.p.v. working forecast; (5) G2 expliciete BU-coverage en geautoriseerde uitzonderingen; (6) G1 koppelen aan versioned Target Package; (7) gelijkblijvend finance-/agentinputbewijs bij decision confirm; (8) idempotente Work/Drive-mutaties; (9) tenantisolatie; (10) autorisatie check op iedere read/write en bij heropende taak.

**P1:** step instance/version rendering, parallel BU-submissions, individuele agent-sessies, Drive-connector policy, historical migration, memory governance (in Spec 11). Blokkades mogen niet als opgelost of als groene `READY` worden getoond zonder geslaagde tests en deploymentbewijs.

## 0.3 Scope van deze spec

**Wel:** Project Space, alle processtapschermen voor W01 en generiek W02–W07, taken creatie/toewijzing, owner/agentverdeling, Task Cockpit AI Cowork, interviews/skills, evidence/versies, deliverables/Drive, approval states, audit/outcomes en de precieze technische integratie.

**Niet opnieuw bouwen:** Financial Baseline-, Target-, Budget-, Scenario-, Decision Optimization- of Forecasting-engines; nieuwe algemene dashboardengine; tweede Work-runtime; tweede autorisatiemodel; ongeautoriseerde automatische formele besluiten. Deze zijn beschreven in Steps 01–09 en aparte enginespecs. Spec 11 bezit Admin, governancebreed, customer-journeypanel, legacy-uitfasering en finale platformacceptatie.

---

# 1. Productarchitectuur — precies waar de gebruiker wat doet

```text
CUSTOMER WORKSPACE                              ADMIN CONTROL PLANE (Spec 11)
├── Performance & Control                      ├── Control Center
├── Planning & Decision Intelligence           ├── Journey Explorer (read-only preview)
├── Projects                                   ├── People / Roles / SoD
│   ├── Project Overview (BEHOUDEN)             ├── Process Studio / Role templates
│   ├── Process Steps ★ NIEUW                  ├── Agent Studio / Skills / Prompts
│   │   ├── Step Workspace — Scope & Targets   ├── Engine Governance / Model Registry
│   │   ├── Step Workspace — BU Submissions    ├── Storage / Drive Policies
│   │   ├── Step Workspace — Reconciliation    └── Audit / Monitoring / Operations
│   │   ├── Step Workspace — Challenge
│   │   ├── Step Workspace — Approval
│   │   └── Step Workspace — Publication
│   ├── Tasks & People ★ UITGEBREID
│   ├── Artifacts & Evidence
│   └── Activity / Audit & Outcomes
├── Task Cockpit → AI Cowork Session ★ UITGEBREID
└── My Sidekick / My Documents
```

**Nooit:** Customer Dashboard integreren als standaard Admin-dashboard; tasks op de twee analytics dashboards; een formele `Approve`-knop in een agentsessie. De Task Cockpit is de enige formele besluitinterface, bereikbaar vanuit iedere stap en de Work-inbox.

## 1.1 Navigatie en routes (voorstel, niet geclaimd geïmplementeerd)

| Route | Scherm | Primair doel |
|---|---|---|
| `/projects` | Projects List | Portfolio van projecten, met accountable projectleider en voortgang |
| `/projects/{projectId}` | Project Overview | Kort overzicht, status, eerstvolgende belangrijke actie |
| `/projects/{projectId}/steps` | Process Steps | Alle stappen van de gepinde procesversie en wat pending is |
| `/projects/{projectId}/steps/{stepKey}` | Step Workspace | **Alle inhoud** van een stap: taken, data, AI, bewijs, deliverables, gates |
| `/projects/{projectId}/steps/{stepKey}/tasks` | Task list in step context | Create, assign, prioritize, track, bulk view (geen bulk approval) |
| `/projects/{projectId}/people` | Tasks & People | Accountable matrix + persoonlijke AI-assistents en werklast |
| `/projects/{projectId}/artifacts` | Artifacts & Evidence | Alle versioned finance/docs/engine outputs en rechten |
| `/projects/{projectId}/activity` | Activity & Audit | Mens/agent/systeem gebeurtenissen, rework, versies |
| `/projects/{projectId}/outcomes` | Audit & Outcomes | Default voor afgeronde projecten; immutable manifest |
| `/work/items/{itemId}` of `?cockpit={id}` | Task Cockpit | Task-specifieke beslissing of uitvoering; nooit dubbel formulier |
| `/work/items/{itemId}?session={sessionId}` | AI Cowork | Onderliggende werkcontext, persoonlijke agent, skills, artifacts |

De routes volgen bestaande `/projects/{id}` en `work`-concepten; exacte Next.js routing bij implementatie afstemmen op repo. Nav-back werkt bij refresh en direct links; ongeautoriseerde routes geven 404 zonder projectnaam of statuslek.

## 1.2 Rollen en verantwoordelijkheden

| Rol | Productverantwoordelijkheid | Mag niet |
|---|---|---|
| `project_lead` / projectverantwoordelijke | Scope, prioriteiten, compleet project, escalaties | Automatisch iedere financiële gate goedkeuren |
| `fpa_analyst` | Baseline/targets voorbereiden, reconciliatie, challenge en taakbeheer binnen scope | Eigen verplichte onafhankelijke controllercheck overrulen |
| `budget_owner` | Eigen BU-submission en bewijs; individueel accountable | Zelf eigen submission onafhankelijk accepteren/financieel goedkeuren |
| `financial_controller` | Onafhankelijke G3-reconciliatie, hard controls | Stale of andere kandidaat als gecontroleerd markeren |
| `head_fpa` | Business G1/G2/G4/G5 voor zover SoD/policy toestaat | Hard controls en tenant-/sourcerechten passeren |
| `fpa_publisher` | G6-publicatiecontrole | Eenzelfde persoon onafhankelijk G5 én G6 laten doen als policy scheiding vereist |
| `data_steward` | DQ/certificering, data incidents | Bedrijfstargets alleen goedkeuren |
| Persoonlijke AI-agent | Opdracht uitvoeren als gecontroleerde adviseur/assistant | `human_owner_id` vervangen, gate aftekenen, eigen beleid wijzigen |
| Platform Admin | Skills/processen/autorisaties beheren, audits inspecteren | Impliciet businessmandaat of onbeperkte financiële leestoegang krijgen |

**Accountability:** elk actief menselijk taakrecord heeft exact één **benoemde `accountable_person_id`**. `assignee`, `contributors`, `reviewer`, `agent_instance`, `requested_by` en `project_lead` zijn aparte velden. Toewijzen aan een rolqueue mag tijdelijk als `UNASSIGNED_PENDING_CLAIM` maar is zichtbaar als **accountability gap**, blokkeert formele voltooiing, en kent een named `routing_owner_id` die verantwoordelijk is om een persoon te laten claimen. Geen onzichtbare "everyone owns it".

---

# 2. Scherm 01 — Project Overview (huidig overzicht behouden)

**Doel:** in 10 seconden antwoord op: welk project, wie is verantwoordelijk, waar zitten we, wat loopt achter, wat wacht op mijn besluit, waar is het bewijs?

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ PROJECTS / QARNET / FY2027 ANNUAL BUDGET                     ACTIVE · W01   │
│ Goal: approved FY2027 budget   Lead: [naam]   Scope: Group + BUs           │
├─────────────────────────────────────────────────────────────────────────────┤
│ Overview | Process Steps | Tasks & People | Artifacts & Evidence | Activity  │
├─────────────────────────────────────────────────────────────────────────────┤
│ [Current stage: G2 submissions] [Pending me: 2] [Pending others: 4]        │
│ [Agent working: 3] [Blocked: 1] [Approved gates: G1]                         │
│                                                                             │
│ G1 ●DONE ── G2 ●IN PROGRESS ── G3 ○ ── G4 ○ ── G5 ○ ── G6 ○              │
│                                                                             │
│ NEXT IMPORTANT ACTION                         PROJECT RESPONSIBILITIES      │
│ BU South submission outstanding               Lead: Person A               │
│ Owner: Person B · due 17 Nov                   Controller: Person C         │
│ [Open process step] [Create task]              AI: assigned assistants      │
│                                                                             │
│ Recent decisions       Key deliverables        Latest AI analysis           │
│ G1 approved v2        Target package v2       Submissions coverage...     │
│ [View history]         [Open artifact]         [Inspect analysis]           │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Bovenste statusstrook:** progress afgeleid van processtatus, geen zelfbedachte `% complete`. Tel `Pending me`, `Pending others`, `Awaiting approval`, `Blocked`, `Agent preparing`, `Approved` afzonderlijk; een status mag niet op meerdere manieren dezelfde taak meetellen. Count zero is `0`, niet verborgen als onbekend. Iedere teller is klikbaar en opent gefilterde takenlijst. Voor teamrollen mag alleen geautoriseerde aggregatie worden getoond.

**Huidige overview-gedachte behouden:** geen vijf KPI-kaarten Revenue/EBITDA als tweede financial dashboard. Wel beperkte context: baseline/ref, approved target/ref, geldige budget/ref als links. Voor financials: open gereguleerd Widget/Analysis detail.

---

# 3. Scherm 02 — Process Steps (nieuw hoofdscherm)

## 3.1 Inhoud en lay-out

```text
┌─ PROCESS STEPS / W01 Annual Budget · template version 3 ──────────────────┐
│ [All] [Pending my work] [Awaiting approval] [Blocked]  View: List / Flow   │
├─────────┬────────────────────────────┬─────────┬────────────┬───────────────┤
│ Stage   │ What happens               │ State   │ Person     │ AI / Action    │
│ Scope   │ Baseline + targets + G1    │ Passed  │ A / Head   │ View package   │
│ Collect │ BU North / South / East... │ Current │ B + owners │ 3 tasks open  │
│ Reconcile│ G3 candidate vs target    │ Pending │ Controller │ Await G2       │
│ Challenge│ G4 business challenge     │ Pending │ A / Head   │ Prepare       │
│ Approve │ G5 final budget            │ Pending │ Head       │ Not ready     │
│ Publish │ G6 official data product   │ Pending │ Publisher  │ Not ready     │
└─────────┴────────────────────────────┴─────────┴────────────┴───────────────┘
```

- Bovenstaande businessstages komen **uit de gepinde procesdefinitie**, niet hardcoded. Baseline en Target Setting mogen als readiness/subflowkaarten vóór G1 worden getoond, zonder te doen alsof ze nu al zelfstandige W01-steps in de repository zijn.
- Iedere stage is klikbaar, ook `not_started`: laat bij voorbaat zien welke input/outputs verwacht worden. Acties blijven geblokkeerd tot de engine/policy de stap activeert.
- `View: Flow` kan de bestaande `Stages.tsx` + React Flow (optioneel) gebruiken; lijst werkt ook zonder canvas. Elk knooppunt toont eigenaar, status, pending count, gate en verantwoordelijke agent.
- Hover/click op `Passed` toont *wie*, *wanneer*, *wat*, exact versioned artifact en gate review. `Ready` zonder checks is nooit `Approved`.
- Dependencies zijn genummerd, duidelijk, dynamisch; step wordt bij rework een **nieuwe iteration** met dezelfde step key en historisch onafhankelijke instantie.

## 3.2 Stepcard, consistent op alle stappen

`step_key`, `iteration`, `display_title`, `stage`, `kind`, `phase`, `status`, `responsible_person`, `accountable_person`, `assigned_agent`, `due_at`, `blocked_reason`, `input_artifact_refs`, `output_artifact_refs`, `pending_task_count`, `pending_approval_count`, `gate_id`, `latest_decision_id`, `review_state`, `last_verified_at`, `data_classification`.

`approved` heeft als bewijs `decision_record` en artifact/policy hashes; `pending_approval` is eigen state; `awaiting_agent` is readiness (niet gelijk aan workflow state). Bestaande `Stages.tsx` gebruikt slechts afgeleide states; uitgebreide status moet via servercontract komen.

---

# 4. Scherm 03 — Step Workspace (het belangrijkste nieuwe productdeel)

## 4.1 Universele detailweergave per processtap

```text
PROJECT / PROCESS STEPS / G2 — COLLECT BU BUDGET SUBMISSIONS
┌─────────────────────────────────────────────────────────────────────────────┐
│ G2 · Submissions     Awaiting owners · Due 19 Nov   Accountable: Person A  │
│ Scope: FY2027 / Group + 4 BUs        Target: Approved v2   Cutoff: Oct 26 │
├────────────┬────────────────────────────────────────────┬───────────────────┤
│ STEP RAIL  │ STEP CONTENT                               │ ACTIVITY / AI     │
│ G1 Passed  │ What must be accomplished                  │ AI findings       │
│ G2 Current │ - Complete all required BU submissions     │ Missing BU...     │
│ G3 Pending │ - Resolve / approve exceptions              │ [Open analysis]   │
│ G4 Pending │                                           │                   │
│ G5 Pending │ INPUTS                                     │ Step owners       │
│ G6 Pending │ Target v2, BU/CC/GL master, baseline v1    │ Person A · Lead   │
│            │ [View lineage / financial widget]          │ Agent: Budget ... │
│            │                                           │                   │
│            │ TASKS          [+ Create task]             │ Pending approvals │
│            │ BU North     Submitted      Person B       │ 1 awaiting...     │
│            │ BU South     Pending        Person C       │                   │
│            │ BU East      In review      Person D       │                   │
│            │                                           │                   │
│            │ DELIVERABLES / EVIDENCE / CHECKS           │ Recent events     │
│            │ Coverage, target gap, exception log...     │ ...               │
│            │                                           │                   │
│            │ [Prepare with AI] [Review G2]              │ [Full audit]      │
└────────────┴────────────────────────────────────────────┴───────────────────┘
```

**Niet alleen een samenvatting:** alle daadwerkelijke inputformulieren, gekoppelde data, acties, taakrijen, tussentijdse outputversies, gatechecks, AI-analyses en geschiedenis zijn op dit scherm zichtbaar óf via een detaildrawer zonder contextverlies te openen. Eén bron van waarheid via serveradaptors; geen dubbele rekenlogica in de frontend.

## 4.2 Verplichte secties met concrete inhoud

| Sectie | Minimaal zichtbare inhoud | Actie / inspectie |
|---|---|---|
| `Objective & Instructions` | Businessdoel, succescriteria, template/stepversie, benodigde beslissingen | Read-only procesinstructies, `Inspect template` |
| `Accountability` | Accountable persoon, uitvoerders, reviewer, assigned personal agents, escalatie en due | `Assign/Reassign` voor bevoegde personen; reason, scope, acceptance |
| `Input & Source` | Source label, data cutoff, certification state, entity/BU scope, artifact IDs, versie | Open financiële widgets of bron/evidence; nooit alle ruwe restricted data |
| `Tasks & Action Plan` | Iedere taak, eigenaar, agents, status, due, blocking dependencies, completion receipt | `Create task`, `Assign`, `Add subtask`, `Open cockpit`, `Escalate` |
| `Step Form / Work Editor` | Dynamisch JSON Schema of engine-specifiek formulier, conceptwaarden en validaties | Save draft, check, submit; backend valideert |
| `AI Analysis` | Executive summary, finding cards, verifieerbare broncitaten, assumptions, alerts, unknowns | Explore `Why`, run approved skills, ask questions, challenge findings |
| `Financial Impact` | Alleen relevante versioned FIN/PLAN/CTRL-widgets, source/metric/engine states | Analyse-popup / scenario preview, geen duplicaat-dashboard |
| `Deliverables` | Baseline/Target/Budget/Scenario/Document references, schema/owner/hash/status | Review, compare revisions, request correction, allowed Drive delivery |
| `Checks & Approvals` | Hard controls, soft advisories, status, approver, SoD, exact artifact version | Open Task Cockpit; geen hidden auto-confirm |
| `Activity & History` | Created/assigned/agent run/review/approval/rework, met actor, timestamp, reason | Audit drawer, verify hash chain |

**Progressive disclosure:** toon standaard 5 actieve panels: `Next action`, `Tasks`, `AI Analysis`, `Artifacts`, `Approval`. Overige via tabs of collapsible secties. In `Completed` read-only; `Blocked` toont oorzaak + eigenaar + concrete oplossing.

## 4.3 Stappen- en taakstatussen

- **Workflow state:** `NOT_STARTED`, `ACTIVE`, `WAITING_FOR_TASKS`, `PENDING_REVIEW`, `PENDING_APPROVAL`, `APPROVED`, `REJECTED_FOR_REWORK`, `BLOCKED`, `COMPLETED`, `CANCELLED`.
- **Task state:** `DRAFT`, `READY`, `ASSIGNED`, `IN_PROGRESS`, `WAITING_ON_AGENT`, `WAITING_ON_PERSON`, `PENDING_REVIEW`, `PENDING_APPROVAL`, `ACCEPTED`, `REWORK_REQUIRED`, `BLOCKED`, `DONE`, `CANCELLED`.
- **Agent execution:** `NOT_REQUESTED`, `QUEUED`, `RUNNING`, `ASKING_USER`, `AWAITING_PERMISSION`, `OUTPUT_READY`, `FAILED`, `REVOKED`.
- **Approval result:** `NOT_REQUIRED`, `NOT_READY`, `AWAITING_HUMAN`, `APPROVED`, `REJECTED`, `OVERRIDE_WITH_REASON`, `BLOCKED_BY_HARD_CONTROL`.
- **Data confidence:** `CERTIFIED`, `REVIEWED_NON_OFFICIAL`, `DRAFT`, `SIMULATED`, `MISSING`, `STALE`, `UNAVAILABLE`.

**Do not collapse:** een taak kan `DONE` zijn zonder de stage `APPROVED` is; een agent kan `OUTPUT_READY` zijn terwijl de verantwoordelijke medewerker nog `PENDING_REVIEW` is. `PENDING` gebruikt altijd een reden en persoon/agent.

## 4.4 Indicatoren met betekenis

Statuscounter `Pending me` = task(s) waarvoor `accountable_person_id=viewer` en actie ontbreekt; `Pending my approval` = gate action voor viewer met geldige rol. `Pending agent` = agent run niet af; `Waiting colleagues` = blockers in afhankelijke tasks. `Approved` = echte `decision_record` of goedgekeurde versie, **nooit** AI-verdict. `Missing evidence` = controle heeft onvoldoende bronnen. Permission-scoped counts mogen niet voor ongeautoriseerde projecten lekken.

---

# 5. W01 volledige processtapschermen — end-to-end inclusief alle inhoud

**Bron:** werkelijk W01-template uit `modules/budgeting_fpa/processes/W01_annual_budget.yaml`; gebruikersgerichte uitbreiding uit Steps 05–08. De huidige template begint met `scope` en bevat geen afzonderlijke baseline/task-per-BU/substep. **Onderstaande subworkspaces en berekeningen zijn te implementeren**, niet als bestaande code te tonen. `G1` is in huidige code *Cycle scope ready*; in doelontwerp wordt hij ook gekoppeld aan de complete, versioned Target Package uit Step 06. Dat vereist een nieuwe gepubliceerde proces-templateversie; oude actieve procesinstanties blijven gepind.

## 5.1 Stap 00 — Baseline Readiness (pre-step / voorbereiding, optioneel subworkflow)

**Klantvraag:** vertrouwen we de FY2026-cijfers waarmee we doelen gaan bepalen?

| Onderdeel | Scherminhoud |
|---|---|
| Accountable | FP&A Analyst; Data Steward eigen DQ-signoff; project lead escalatie |
| Inputs | `pl_actual`, `bs_balance`, `driver_actual`, FX, fiscal period, source vintage, cutoff; Qarnet tot oktober 2026 |
| Editable work | Scope, cutoff keuze, DQ-exceptions, tie-out requests; bronwaarden niet zomaar bewerkbaar |
| AI | Diagnose van uitzonderingen, verklaarbare variance drivers, ontbrekende bronverwijzingen; **geen nieuwe financiële feiten** |
| Tasks | `Reconcile GL`, `Confirm FX vintage`, `Resolve missing BU mapping`, `Review HR restricted data` |
| Engine | Deterministische P&L/BS-reconciliatie, eigen bronchecks, baseline fingerprint |
| Outputs | `FinancialBaselineRef vN`, control receipts en blockers; niet als certified zonder checks |
| Approval | Data Steward certificeert DQ, FP&A gebruikt baseline; geen verborgen G1-goedkeuring |
| UI | `Baseline Status` + Financial Evidence drawer + `Create task` + `Ask Diagnostics` |

**Voorbeeldstates:** 17 controles geslaagd is illustratief, alleen tonen als echt resultaat. Onbekende cashflowstatus `NOT_CERTIFIED`. `FY2026 Nov/Dec actuals` ontbreekt; nooit achteraf verzinnen.

## 5.2 Stap 01 — Scope & Financial Targets + G1

**Scherm `scope`**: één editor met tabs `Scope`, `Baseline`, `Targets`, `Allocations`, `Driver assumptions`, `AI challenge`, `Evidence`.

| Onderdeel | Scherminhoud / functionaliteit |
|---|---|
| Accountable | FP&A Analyst voor voorstel; Head of FP&A voor G1 besluit |
| Inputs | baseline immutable ref, FY2027 horizon 12 maanden, entity/BU hierarchy, FX policy, official forecast ref of expliciet `MISSING` |
| Form fields | FY2027, currency, entity scope, BUs, owner map, Revenue/EBITDA/OPEX/CAPEX/Cash targets, method, rationale, source/assumption refs |
| Targets | Groep / legal entity / BU / maand; currency/consolidation rules; geen blinde EBITDA/cashallocatie |
| AI analysis | Target Advisor: gaps vs comparable periods, driver rationale, constraints, warnings, scenario challenge; met evidence |
| Tasks | `Validate target assumption`, `Review BU allocation`, `Obtain treasury cash floor`, `Prepare G1 brief` |
| Outputs | `TargetPackage vN` met hash, baseline ref, validation receipt, scope completeness en target diff |
| G1 | Eén Head FP&A human approval in Task Cockpit; goedgekeurd TargetPackage exact gepind, postgate review vereist |
| Hard blocks | Geen baseline/scope, onvolledig targettype, ongeldige entity grant, ontbrekende verifieerbare cijfers of SoD violation |
| Pop-ups | `Target Allocation`, `Driver Impact`, `Evidence`, `Version compare`, `AI assumptions` |

**G1 detail** toont `Requested`, `Waiting for human`, `Approved by`/`Returned by`, timestamp, reason, package/hash, gate check details en AI-reviewstatus; `Approved` zonder beslissing is onmogelijk.

## 5.3 Stap 02 — Collect BU Submissions + G2

**Scherm `collect`:** BU-overzicht + iedere BU-click opent `Submission Detail`. Inline taskcreatie en owner/agenttoewijzing.

| Onderdeel | Scherminhoud / functionaliteit |
|---|---|
| Accountable | Iedere BU-submission heeft één named Budget Owner; FP&A Analyst consolideert G2 evidence |
| Inputs | Approved TargetPackage vN, budget dimensions (GL/CC), prior spend/driver context, period mapping |
| Editable | `Budget lines` per maand, assumptions, OPEX categories, CAPEX, headcount, drivers, comment, attachments |
| Task actions | Maak BU-task, eigenaar kiezen, contributor toevoegen, per-persoon AI-helper starten, due date, handoff/return |
| AI | Budget Assistant per BU: verklaar drivergap, vergelijk historie, lees documenten waar toegestaan, maak conceptregels |
| Controls | Aantal expected/received/accepted, scope en role match, duplicate submissions, version gaps, missing support |
| Outputs | BU immutable submissions en `SubmissionCoverageReceipt`, accepted-exception list met BU, reden, eigenaar, impact |
| G2 | Head of FP&A beoordeelt `complete` vs geautoriseerde expliciete uitzonderingen; niet generiek 'some missing' |
| Pop-ups | `Submission Gap`, `Owner workload`, `Variance`, `Evidence`, `Missing BU exception` |

**Checklist:** expected owners exact vanuit scope; `submitted` ≠ `accepted` ≠ `approved`; uitzondering vraagt eigen evidence, bevoegdheid en uitvoerbare beheersmaatregel. Self-acceptance van eigen BU-plan verboden.

## 5.4 Stap 03 — Calculate & Reconcile + G3

**Scherm `calculate`:** gecontroleerde financiële kandidaat met tabs `P&L`, `BS`, `Cash`, `Target reconciliation`, `Exceptions`, `Engine run`.

| Onderdeel | Scherminhoud / functionaliteit |
|---|---|
| Accountable | FP&A Analyst voor kandidaat; Financial Controller voor onafhankelijke G3 |
| Inputs | Alle accepted submissions, exact TargetPackage vN, FX/consolidation policy, financiering/operatie assumptions |
| Engine | Bestaande deterministic statements/reconciliation; *NIET* toevallige working forecast |
| Controls | P&L budget totals, target tieout, BS identity, cash tie, no closed period changes, eliminated intercompany |
| AI | Finance Review Agent verklaart verschillen met cited evidence, geen pass/fail zonder receipt |
| Task actions | `Resolve balance gap`, `Fix BU driver`, `Verify cash assumption`, `Request supporting document` |
| Outputs | Exact `BudgetCandidate vN`, financial engine run id, input/config hashes, material differences |
| G3 | Controller mag alleen exact dezelfde kandidaatversie goedkeuren die finance engine certificeert |
| Pop-ups | `3-statement trace`, `Account reconciliation`, `Target gap`, `Engine passport`, `AI explanation` |

Een mislukte hard check blokkeert G3; een nieuwe lijnedit **invalideert** eerder berekende ontvangstbewijzen. `Run successful` zonder issue betekent niet dat `approved` is.

## 5.5 Stap 04 — Challenge & Revise + G4

**Scherm `challenge`:** Challenge Register met `Open`, `Needs BU response`, `Revision ready`, `In review`, `Resolved`, `Escalated`.

| Onderdeel | Scherminhoud / functionaliteit |
|---|---|
| Accountable | Elke challenge één FP&A accountable; BU response één budgetowner; Head FP&A voor G4 |
| Inputs | BudgetCandidate vN, prior variances, driver/context docs, G3 receipts |
| Editable | Challenge type, target, BU, owner, required response, rationale, economic impact and due |
| AI | Opportunity/Scenario Challenger: cite-based opportunities, plausible alternatives en ontbrekende aannames |
| Tasks | `Explain maintenance OPEX`, `Provide contract evidence`, `Re-run candidate`, `Review revised phasing` |
| Decision session | Selecteer reworkoptie → AI interview → skills → side-by-side impact → documentgen; **nog geen approval** |
| Outputs | ChallengeCase, revision delta, revised BudgetCandidate vN+1, re-run receipts, unresolved issues |
| G4 | Head controleert response coverage, material issues en governance; terugsturen behoudt vorige historie |
| Pop-ups | `Challenge details`, `Assumption diff`, `Decision alternatives`, `Scenario verification`, `Audit` |

**Special:** data extraction vanuit contract alleen wanneer ACL toegestaan; een scenario/optimizer als **non-production** label totdat engines werkelijk geïntegreerd zijn.

## 5.6 Stap 05 — Final Approval + G5

**Scherm `approval_gate`:** `Budget Approval Package` met samenvatting, versieverschil, G3/G4 evidence, hard control receipts en onverwerkte issues.

| Onderdeel | Scherminhoud / functionaliteit |
|---|---|
| Accountable | Named Head of FP&A, onafhankelijk van in template uitgesloten submitters |
| Input | Final recalculated BudgetCandidate vN, exact target/baseline refs, reviewmanifest, hard control proof |
| AI | Decision Preparer: terugbrengen tot beslissing, risks, evidence en policy gaps; geen auto-approval |
| Tasks | `Review unresolved exception`, `Request clarification`, `Confirm funding headroom` |
| Actions | `Approve exact version`, `Send back for rework`, `Block/escalate`; rationale verplicht |
| Outputs | Immutable approval certificate/ref, source hash, policy/actor/SOD receipt |
| Pending UI | `Waiting for Head FP&A` zolang geen menselijke beslissing; Agent Review kan `advisory` zijn |
| Hard blocks | Stale candidate, wrong input hash, wrong reviewer, SoD, finance control FAIL, missing evidence |

**Belangrijk:** `Approve` bevestigt het budget, niet de downstream succesvolle distributie. Verkeerde of verlopen pakketversie geeft `409` met `Reopen current package`.

## 5.7 Stap 06 — Publish & Verify + G6

**Scherm `publish_gate`:** `Publication Readiness` + `Consumer Delivery` met afzonderlijke statuskolommen.

| Onderdeel | Scherminhoud / functionaliteit |
|---|---|
| Accountable | Named Publisher, onafhankelijk volgens SoD-policy |
| Inputs | G5 approval certificate, approved immutable budget, manifest/hash, target/metric versions |
| AI | Publish Reviewer, contract compliance, consumer inventory, no agent publish authority |
| Tasks | `Check mapped metrics`, `Verify budget data product`, `Investigate failed delivery`, `Re-run consumer health` |
| Actions | `Verify publication`, `Publish canonical version`, `Retry consumer` (bevoegde rol) |
| Outputs | BudgetPublication vN, immutable data product, idempotent outbox events |
| Status 1 | `APPROVED` — menselijke G5-beslissing bevestigd |
| Status 2 | `OFFICIALLY_PUBLISHED` — canonical transactiebewijs G6 succesvol |
| Status 3 | `CONSUMER_DELIVERED` — individueel per dashboard/ontology consumer receipt |
| Hard blocks | Geen G5, mismatch hash, verkeerde namespace of cross-tenant consumer, undisclosed version drift |

`Published` is niet hetzelfde als `dashboard refreshed`; vertraagde consumer blijft `DELIVERY_PENDING` met retry/incident.

## 5.8 Stap 07 — Completed Project: Audit & Outcomes

**Scherm `done`/`outcomes`:** default voor afgerond project en **standaard read-only**. Toon Approved Budget vN, publication evidence, consumer outcomes, alle gates met menselijke identiteiten, rework loop, original vs final target diff, AI analyses met versioned tools, export manifest. Elke downstream niet-afgeronde levering blijft zichtbaar als open issue, ook nadat formele G6 voltooid is.

**Artifacts:** published budget, target set, baseline, model outputs, challenge cases, decision records, immutable manifests. Een Drive-export heeft externe referentie maar is niet de brondatabase voor financiële approval. `Create follow-up` start nieuw work item, geen stille heropening van afgesloten historie.

## 5.9 Overige W02–W07 processen

Een nieuwe proces-template levert zelf metadata, schema's, states, verantwoordelijken, AI-capabilities en gatechecks. De **universele Step Workspace** rendert die onafhankelijk van W01; geen ongedocumenteerde W02–W07-businesslogica uitdenken. Indien form/engineadapter ontbreekt: `Not configured` met eigenaarschap, niet een leeg scherm dat op voltooid lijkt. Generieke schermen voor Forecast Cycle, Variance Investigation, Budget Control, Peer Benchmark, Workforce en aanvullende workflows worden pas geactiveerd na hun eigen contract/fixture/ACL-tests.

---

# 6. Scherm 04 — Tasks & People (aanmaken, toewijzen en individueel accountable)

## 6.1 Task creation drawer

**Actie:** `+ Create task` vanuit Project Overview, Process Step, Challenge, WorkBoard of AI Work Session.

```text
CREATE TASK
Title *                  [Validate FY2027 maintenance OPEX assumptions    ]
Project / Step *         [FY2027 Annual Budget / G4 Challenge           ]
Task type                [Analysis | Data request | Review | Decision ...]
Description / DoD *      [What good looks like                          ]
Accountable person *     [Search permitted people                       ]
Contributors             [Multiple permitted co-workers                 ]
Assigned agent           [Personal Finance Analyst · published v2      ]
Due date / priority      [2026-11-19] [High]                           
Entity & data scope *    [BU South]                                     
Dependencies             [G3 verified BudgetCandidate v3]              
Required evidence        [Contract, source-vintage, budget row refs]   
Deliverables              [Analysis brief.md] [Impact table.xlsx]      
Governance               [Scope OK] [No self-approval] [DLP policy]     
[Cancel] [Preview assignments] [Create task]
```

**Server validates:** process active and step allows tasks, user `work:create`/appropriate scope, recipient active, accountable person has business authorization for all task entities, no assignment across tenant or restricted doc ACL, due date policy, dependency graph acyclic, SoD constraints, chosen agent available to user and required skill scopes. If no eligible person: create permitted routing/escalation request with named routing owner, *not* anonymous completion-ready work item.

**Auto-generated vs manual:** suggested tasks prepared by AI are drafts, requiring human confirmation. System-generated follow-ups by deterministic policy may be created only under an explicitly approved process rule with accountable person resolved; agent attribution separate from creator. AI never invents employee identities or chooses unauthorized recipients.

## 6.2 Assignment model — separate four concepts

| Object | Meaning | Example |
|---|---|---|
| `accountable_person_id` | Exactly one named individual who answers for outcome | FP&A Analyst A |
| `assigned_executor_id` | Person doing a task (can equal accountable) | Budget Owner B |
| `contributors[]` | Consulted / optional co-creators, not an implicit decision quorum | Engineer, Finance SME |
| `agent_instance_id` | Software assistant serving one person on a task | `agent-profile-finance` bound to B |
| `independent_reviewer_id` | Named person validating output, possibly not the task owner | Controller C |
| `gate_decision_actor_id` | Final human permitted to accept a specific route | Head FP&A D |

**Example:** BU South budget owner B owns the submission; Personal Finance Agent B can propose monthly lines; FP&A Analyst A coordinates; Controller C reviews; Head D approves G2 as permitted. **The agent cannot become B.** Agent is `actor_type=agent` with `on_behalf_of=B` where allowed, never `actor_type=human`.

## 6.3 Per-person agents: wat bedoelen we technisch?

- Gebruiker kan onder `Tasks & People > My AI Assistants` uit **goedgekeurde agenttemplates** een persoonlijke agent **instantiëren** (`name`, doel, skill-subset, contextvoorkeuren, toegestane outputs, voor welk werkitem/project). **Geen eigen onbeheerde agentservice of prompt die tools rechten vergroot.**
- Bij taaktoewijzing kies je `Assign agent` voor de **accountable of uitvoerende persoon**: hij krijgt een eigen **agent instance** met toegang alleen binnen hun **actuele** grants. Een project lead kan niet namens iemand een persoonlijke agent met bredere datarechten aanmaken.
- Een agentinstance heeft **exact één human sponsor** en **precies één scope-owner**; mag meerdere taken van die persoon bedienen met aparte execution contexts en memories. Geen cross-person geheugen of prompts zonder expliciete ACL en policy.
- Bij herassign worden oude agenttoegang en approvals opnieuw geëvalueerd; lopende runs worden gepauzeerd/afgebroken indien scope verandert. Audit bewaart de oude assignments; nieuwe eigenaar krijgt niet automatisch rechten op oude restricted artifacts.
- Er bestaat ruimte voor `Shared Team Agent` onder functionele eigenaar, maar iedere taak krijgt nog steeds één named human accountable; gedeelde agents krijgen geen blanket-access.

## 6.4 RACI in de Project Space

RACI matrix per stage heeft `A` (exact één persoon), `R` (één of meer), `C`, `I`, `AI assigned`, `Approver`, `SOD check`. **Niet iedere verantwoordelijke medewerker krijgt impliciet approve-macht.** Template-editor beheert role requirements, runtime instantie bindt mensen, en incident/approval registreert exacte actor-ID.

## 6.5 Overzichtsfilters en acties

- Filters `All`, `Mine`, `My approvals`, `Agent preparing for me`, `Assigned to others`, `Blocked`, `Overdue`, `Awaiting evidence`, `Completed`, `Returned`.
- Columns `Task`, `Step`, `Owner`, `Executor`, `Agent`, `Pending from`, `Due`, `Status`, `Latest AI finding`, `Evidence`, `Actions`.
- `Create task`, `Edit draft`, `Assign`, `Reassign`, `Request review`, `Return with reason`, `Escalate`, `Open Task Cockpit`, `Mark admin done` only when no formal gate, `View audit`.
- Bulk assignment allowed only within strict eligibility and each task logged separately; **never bulk-approve budget gates**.
- Overdue tasks do not auto-approve; escalation creates notification and named follow-up owner.

---

# 7. Scherm 05 — Task Cockpit AI Collaborative Work (Claude Cowork-style, governed)

## 7.1 Nieuwe correctie: één work item, niet een tweede cockpit

`WorkFocus` bestaande keuzekaarten blijven. Nieuw action label `Work with AI` verschijnt **na** een geselecteerde optie. Huidige `Discuss with AI` blijft Explain modus. `Confirm decision` blijft uitsluitend via bestaande `work/decisions.py`. AI-work sessie verandert de Work-route niet totdat gebruiker expliciet verifieert en het besluit bevestigt.

```text
TASK COCKPIT — G4 Maintenance OPEX
┌────────────────┬───────────────────────────────┬────────────────────────┐
│ Decision 25%   │ Work with AI 45%             │ Artifacts / Proof 30% │
│ Option B       │ Agent: My Finance Coworker   │ [Analysis brief.md]    │
│ Selected/DRAFT │ Plan 2/5                    │ [Impact.xlsx]          │
│ Evidence v12   │ 1 Interview user            │ [Financial receipt]    │
│ Risk/Impact    │ 2 Read approved data        │ Drive: SYNC_PENDING    │
│ Change option  │ 3 Run scenario (if enabled) │ Evidence/citations     │
│                │ 4 Draft finance brief       │ Review changes         │
│                │ 5 Request human review      │                        │
│                │ [Answer question] [Run step]│                        │
├────────────────┴───────────────────────────────┴────────────────────────┤
│ [Save draft] [Ask AI to revise] [Review package]      [Confirm decision]│
└────────────────────────────────────────────────────────────────────────┘
```

## 7.2 Collaboratieve sessiefasen

| Fase | Gebruiker ziet | Agent uitvoer | Veiligheidscontrole |
|---|---|---|---|
| `PROPOSE_PLAN` | 3–7 concrete stappen, deadline, outputs, benodigde skills | Ontwerp plan vanuit selected route + pinned context | Plan niet automatisch geautoriseerd |
| `INTERVIEW` | Eén relevante vraag tegelijk + `Unknown`/`Skip` waar toegestaan | Vraag ontbrekende aannames, leg antwoorden met provenance vast | Geen repeated questions voor bekend bewijs |
| `PREPARE` | Bronnen, data scope en inspecteerbare context | Haal approved data/doc refs op | ACL, currency/period, source version check |
| `EXECUTE_SKILLS` | Running tool, input, expected output, progress | Finance/forecast/diagnostics; scenario/optimization alleen als verified | Tools binnen capability policy, geen vrije SQL buiten chat |
| `DRAFT_OUTPUTS` | Live MD/XLSX/DOCX/PDF/etc met labels | Werk productspecificatie en evidence uit | Classificatie, template, numerieke invarianten |
| `REVIEW_OUTPUTS` | Inline comments, diff, accept/revise draft | Corrigeer op verzoek, behoud versies | Mens accepteert drafts, geen G5 approval |
| `SAVE_ARTIFACTS` | Internal saved, Drive allowed/blocked/synced | Outbox job schrijft naar geconfigureerde bestemming | DLP, consent, destination ACL, checksum |
| `SUBMIT_DECISION` | Exacte route, bronnen, rationale, open blockers | Levert alleen voorbereidingsmanifest | Bestaande human decision endpoint, SoD, gatecheck |

**Session lifecycle:** `DRAFT`, `PLAN_READY`, `IN_PROGRESS`, `WAITING_FOR_USER`, `WAITING_FOR_TOOL`, `READY_FOR_HUMAN_REVIEW`, `REWORK`, `FINALIZED_AS_DRAFT`, `CANCELLED`, `FAILED`, `STALE`. Geen overgang van `AI-DRAFT` naar `APPROVED` zonder human gate.

## 7.3 Interview blueprints en verplichte velden

`ff.interview.budget.challenge.v1`: kind/oorzaak, periode, affected BU, accountable person, evidence, proposed delta, cash/capex timing, irreversibility, stakeholder approval.  
`ff.interview.target.assumptions.v1`: expected FY, revenue/volume/price, EBITDA sign/driver, FX vintage, cash floor, evidence, risk, owner.  
`ff.interview.submission.v1`: budget scope, GL dimension, monthly phasing, contracts, FTE, due and exceptions.  
`ff.interview.publication.v1`: approval certificate ref, publication scope, consumer bindings, rollback/checksum.

Per antwoord: `known_from_governed_source`, `user_confirmed`, `agent_inferred_unverified`, `missing`, `contradicted`, `not_applicable`. Vraag geen cijfers die al in een actuele evidence-ref staan. Bij conflict vraagt agent welke bron leidend is **zonder zelf officiële brondata te overschrijven**.

## 7.4 Skills (kan een agent daadwerkelijk doen?)

| Skill | Bind naar | Status in repo / beleid |
|---|---|---|
| `ff.skill.work.evidence_read` | Work evidence + permitted document RAG | Bestaande basis; adapter |
| `ff.skill.interview.finance` | Nieuwe Interview Blueprint en answer store | Nieuw te bouwen |
| `ff.skill.finance.reconcile` | Existing finance statements/controls | Engine bestaand; exact artifact binding vereist |
| `ff.skill.forecast.explain` | Prediction Engine, official runs/passport | Bestaande componenten; status/ACL check |
| `ff.skill.diagnostics.investigate` | Variance/DQ engine en verified evidence | Uitbreiding, niet automatisch officieel |
| `ff.skill.scenario.whatif` | Scenario Simulation Engine | **Release-gated tot verified integratie** |
| `ff.skill.optimization.compare` | SciPy/HiGHS kern, Optimization Engine | **Release-gated; geen productieclaim** |
| `ff.skill.document.generate` | Governed document templates | Nieuw adapter+renderer |
| `ff.skill.spreadsheet.generate` | Typed formula and source refs | Nieuw; formules en CSV injection testen |
| `ff.skill.artifact.drive_export` | Governed storage connector | Nieuw; expliciete policy, outbox, receipts |
| `ff.skill.memory.propose` | Governed Memory proposals (Spec 11) | Alleen voorstel; nooit stilzwijgend actief |

## 7.5 Promptcontracten voor AI Cowork

**`ff.work.cowork.coordinator.v1` — system prompt contract:**

> You are the Frontier Finance task-scoped collaboration coordinator. You serve one authorized human sponsor on one pinned work item. Never claim to be the human owner, decision-maker, or approver. Read only current authorized source references; preserve currency, fiscal period, entity scope, approval state, artifact and source version. Present a short editable plan, interview for missing material assumptions, and invoke only approved skills via the governed gateway. Do not invent numerical results, source documents, employee identities or successful engine runs. Never silently update official finance, plans, budgets, permissions, workflows or external files. Prepare draft artifacts, show provenance and uncertainty. If evidence is stale, a required engine is unavailable, or policies deny an action, stop that step and explain the blocker. The final human decision is made only through the Work approval service.

**`ff.work.interview.finance.v1` — system prompt contract:**

> Ask the smallest number of relevant questions to resolve the next blocker. Prioritize risk and missing evidence over generic background. Use approved project answers and cite existing context rather than asking it again. Separate sourced fact, user assertion and unverified inference. Provide explicit 'unknown' where allowed; when a material required answer remains unknown, do not mark readiness as complete. Convert answers to a typed, versioned InterviewAnswer manifest and ask for confirmation before finance input is committed to a draft.

**`ff.work.task.plan.v1` — system prompt contract:**

> Given the process step, proposed option, permitted skills, owner scope and deadline, produce 3–7 ordered steps with clear dependencies, output formats, required user input and risk. Do not auto-create tasks or assign people; create human-reviewable task proposals. Label unlicensed/disabled/not-tested tools as unavailable. Each step must declare its action class: read, compute, propose, draft, external write or human decision.

**`ff.work.output.review.v1` — system prompt contract:**

> Audit draft outputs for source traceability, finance tieouts, contradictory assumptions, restricted-data leakage, stale refs, unrun models, missing file checksum and unapproved changes. Return specific actionable findings with source references and severity. Do not output a blanket 'PASS' if any required evidence is missing; do not approve financial gates.

**`ff.work.agent.personalize.v1` — system prompt contract:**

> Personalize tone, explanations, interview sequencing and permitted output templates for the sponsoring employee without changing base tool permissions, financial definitions, policy constraints, data scope, or Work/SoD rules. Do not store sensitive personal preferences without an approved, scoped memory policy. Record agent profile and prompt version; avoid impersonating the sponsor.

Prompt metadata must store `prompt_id`, version, hash, model/setting, tool policy, scenario eval suite. Text shown above is **proposed** and not registered or executed.

---

# 8. Scherm 06 — Artifacts, Evidence & Automatic Drive Delivery

## 8.1 Source-of-truth

- Canonical, financially binding baseline/target/budget/decision manifests live in Frontier's governed stores, not in a personal Drive directory.
- Files are **draft deliverables** or published/exported copies with verified version references and access policy.
- Store each generated file in an internal artifact store **before** export: `artifact_id`, version, content hash, owner, classification, source_refs, generation run, expiry/retention and allowed destinations.
- External Drive URL never replaces an internal audit reference; Drive deletion does not erase mandatory financial audit data.

## 8.2 Folder layout (concept, destination only after consent/configuration)

```text
Frontier Finance / <tenant-safe-name> / Projects /
  <project-code-safe> /
    00_Project_Overview /
    01_Baseline_and_Targets /
    02_Submissions /
    03_Reconciliation /
    04_Challenge /
    05_Approval /
    06_Publication /
    99_Audit_and_Outcomes /
      <step-key> / <work-item-id> / <artifact-name>__vNN.ext
```

For **personal Drive** store only policy-approved nonrestricted exports with user's explicit connection and allowed destination. Prefer tenant-owned Google Shared Drive / SharePoint for client-confidential financial data; require admin approved DLP profile. Other file formats `md`, `txt`, `docx`, `pdf`, `xlsx`, `pptx`, `csv`, `json`, `html` when renderer/schema and classification permit. Never copy credentials or raw restricted HR/SAP data by default.

## 8.3 Drive state machine + retries

`NOT_CONFIGURED → INTERNAL_DRAFT_SAVED → CLASSIFICATION_CHECK → APPROVAL_REQUIRED/READY_TO_EXPORT → QUEUED → UPLOADING → EXTERNAL_VERIFIED → SYNCED`. Alternative `POLICY_BLOCKED`, `PERMISSION_DENIED`, `FAILED_RETRYABLE`, `FAILED_PERMANENT`, `STALE_VERSION`, `REVOKED`.

Drive job uses `(tenant_id, artifact_id, artifact_version, destination_id)` as idempotency key; verify returned ID/URL, name, MIME, hash (when supported), location and access. Recoverable failures requeue with backoff and caps; do not claim `Saved ✓` while upload is queued. On every external write record `requested_by`, human sponsor, classification, policy, external resource ID, timestamp, outcome; publish event only after receipt.

**Current chat connection is not evidence of production storage integration:** Drive actions depend on authorization. An attempted earlier spec upload did not complete due to permission denial; this must not be represented as synced.

## 8.4 Artifacts UI

`File | Related task | Created by (person/agent) | Human accountable | Internal version | Source version | Classification | Review | Drive | Actions`. File preview should show exact source + project/task links; changes after human review create a new artifact revision. User may compare MD diff, XLSX numeric/financial bridge, PPT/PDF previews, audit. `Approved` labels only for financial artifacts with actual approved decisions; accepting draft file is `REVIEWED_DRAFT`.

---

# 9. Backend: canonieke modellen en APIs

## 9.1 Hergebruik bestaande runtime, niet vervangen

- UI extends `frontend/components/work/{Projects,Stages,WorkBoard,WorkFocus,Cockpit,Sidekick}.tsx`.
- Backend extends `auto_ontology/server/work/{router,runtime,items,prework,context,evidence,decisions,gate_review,store}.py`.
- Agent registry/harness reuses `auto_ontology/harness/gateway.py` and `server/packs/library.py` where matching; no new unrestricted tool gateway.
- Financial engines and versioned data products read via adapters; never a second calculation in Project UI.
- Existing `work_event` and Work outbox store transitions; new session/assignment tables additive. Validate actual SQL schema/migrations before applying examples below.

## 9.2 Core data contracts (proposals)

```typescript
interface ProjectStepView {
  tenantId: string; projectId: string; processId: string;
  templateVersionId: string; stepKey: string; stepInstanceId: string;
  iteration: number; displayTitle: string; kind: string;
  status: string; blockingReasons: string[];
  accountablePersonId: string | null; reviewerPersonId?: string | null;
  assignedAgentInstanceIds: string[]; allowedActions: string[];
  inputs: ArtifactRef[]; outputs: ArtifactRef[];
  tasks: TaskSummary[]; aiAnalyses: AiAnalysisSummary[];
  gate?: { id: string; decisionId: string | null; checkReceiptIds: string[];
           reviewStatus: string; decidedBy: string | null; decidedAt: string | null };
  updatedAt: string; latestEvidenceHash: string | null;
}
interface TaskCreate {
  projectId: string; processId: string; stepInstanceId: string;
  title: string; description: string; acceptanceCriteria: string[];
  accountablePersonId: string; executorPersonId?: string;
  contributors?: string[]; agentInstanceId?: string;
  scope: { entityIds: string[]; buIds: string[]; costCenterIds: string[] };
  requiredEvidenceKinds: string[]; dueAt?: string; priority?: string;
  dependsOnTaskIds: string[]; idempotencyKey: string;
}
interface PersonAgentInstance {
  id: string; tenantId: string; humanSponsorId: string;
  agentDefinitionId: string; definitionVersion: number;
  enabledSkills: string[]; allowedTaskScopes: string[];
  assignmentStatus: 'ACTIVE'|'PAUSED'|'REVOKED';
  contextPolicyVersion: string; createdById: string; createdAt: string;
}
interface CoworkSession {
  id: string; tenantId: string; workItemId: string; optionId: string | null;
  humanSponsorId: string; accountablePersonId: string;
  agentInstanceId: string; agentDefinitionVersion: number;
  policyVersion: string; sourceHash: string; status: string;
  planVersion: number; artifactRefs: ArtifactRef[];
  pendingUserQuestionId?: string; createdAt: string; updatedAt: string;
}
interface ArtifactRef { id: string; version: number; type: string; hash: string;
  classification: string; reviewStatus: string; sourceState: string; }
```

## 9.3 Proposed schema extensions (abridged)

```sql
-- Migration template only. Reconcile existing work_item and work_project schema first.
CREATE TABLE IF NOT EXISTS work_task_accountability (
  tenant_id TEXT NOT NULL,
  work_item_id TEXT NOT NULL,
  accountable_person_id TEXT NOT NULL,
  executor_person_id TEXT,
  reviewer_person_id TEXT,
  assigned_by TEXT NOT NULL,
  assignment_version BIGINT NOT NULL DEFAULT 1,
  assignment_reason TEXT NOT NULL,
  effective_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY(tenant_id, work_item_id),
  FOREIGN KEY(tenant_id, work_item_id) REFERENCES work_item(tenant_id,id)
);
CREATE TABLE IF NOT EXISTS work_person_agent (
  tenant_id TEXT NOT NULL, id TEXT NOT NULL,
  human_sponsor_id TEXT NOT NULL, agent_definition_id TEXT NOT NULL,
  agent_definition_version INTEGER NOT NULL,
  skill_refs JSONB NOT NULL DEFAULT '[]', scope JSONB NOT NULL DEFAULT '{}',
  status TEXT NOT NULL, created_by TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY(tenant_id,id)
);
CREATE TABLE IF NOT EXISTS work_ai_session (
  tenant_id TEXT NOT NULL, id TEXT NOT NULL,
  work_item_id TEXT NOT NULL, option_id TEXT,
  human_sponsor_id TEXT NOT NULL, accountable_person_id TEXT NOT NULL,
  agent_instance_id TEXT NOT NULL, policy_version TEXT NOT NULL,
  source_hash TEXT NOT NULL, status TEXT NOT NULL,
  plan_version INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY(tenant_id,id),
  FOREIGN KEY(tenant_id, work_item_id) REFERENCES work_item(tenant_id,id),
  FOREIGN KEY(tenant_id,agent_instance_id) REFERENCES work_person_agent(tenant_id,id)
);
CREATE TABLE IF NOT EXISTS work_ai_interview_answer (
  tenant_id TEXT NOT NULL, id TEXT NOT NULL, session_id TEXT NOT NULL,
  question_key TEXT NOT NULL, answer JSONB NOT NULL,
  authority TEXT NOT NULL, answered_by TEXT, version INTEGER NOT NULL,
  source_ref JSONB, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY(tenant_id,id),
  FOREIGN KEY(tenant_id,session_id) REFERENCES work_ai_session(tenant_id,id)
);
CREATE TABLE IF NOT EXISTS work_artifact_export (
  tenant_id TEXT NOT NULL, id TEXT NOT NULL, artifact_id TEXT NOT NULL,
  artifact_version INTEGER NOT NULL, external_system TEXT NOT NULL,
  destination_id TEXT NOT NULL, external_file_id TEXT,
  policy_version TEXT NOT NULL, status TEXT NOT NULL,
  requested_by TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
  last_error TEXT, verified_at TIMESTAMPTZ,
  PRIMARY KEY(tenant_id,id),
  UNIQUE(tenant_id,artifact_id,artifact_version,external_system,destination_id)
);
```

Mandatory additional FK/checks: tenant-consistent actor IDs via actual identity directory; no cross-tenant `agent_instance`/task ref; status enum or CHECK constraints; `assignment` history append-only event record; idempotency hash; state transitions guarded by `expected_version`; all read/write paths authenticated. **Do not ship migration without adapting to the actual existing schema.**

## 9.4 Proposed API endpoints (not currently implemented)

| Method | Endpoint | Contract / safety |
|---|---|---|
| GET | `/work/projects/{projectId}/overview` | Stats per viewer scope + latest step artifacts |
| GET | `/work/projects/{projectId}/steps` | Pinned process versions and visible step instances |
| GET | `/work/projects/{projectId}/steps/{stepInstanceId}` | Full step bundle + allowed actions + freshness |
| POST | `/work/projects/{projectId}/steps/{stepInstanceId}/tasks` | TaskCreate, named accountable, idempotency |
| POST | `/work/items/{itemId}/reassign` | Reason, eligibility, expected version, re-check SoD |
| GET | `/work/projects/{projectId}/people` | Role/owner/agent matrix, ACL redaction |
| POST | `/work/people/me/agents` | Create person-scoped instance from approved definition |
| POST | `/work/items/{itemId}/cowork` | Start pinned option/session after authorization |
| GET | `/work/cowork/{sessionId}` | Plan, answers, run statuses, output refs |
| POST | `/work/cowork/{sessionId}/answer` | Typed answer + expected revision, no decision |
| POST | `/work/cowork/{sessionId}/skills/{skillId}/run` | Gateway enforced schema/permissions/limits |
| POST | `/work/cowork/{sessionId}/artifacts` | Draft artifact creation, DLP before export |
| POST | `/work/artifacts/{artifactId}/exports` | Authorized idempotent Drive export request |
| GET | `/work/artifacts/{artifactId}/exports` | Actual receipts and errors, never guessed success |
| GET | `/work/projects/{projectId}/outcomes` | Completed project audit manifest or pending dependencies |

**Keep existing:** `/work/items/{id}`, `/work/items/{id}/prepare`, `/work/items/{id}/decide` (as defined in current router); do not implement alternate approval endpoint in session. Legacy routes continue until Spec 11 controlled cutover.

## 9.5 Transactional guarantees and event names

- Create task = validate requester/recipient/scope/dependencies + insert work item/accountability + event/outbox in one transaction.
- Reassign = compare-and-swap `expected_version`; record `from`/`to`, reason, effective rights and active agent revocations atomically.
- Start session = option only draft, pinned source hash, human sponsor and agent version. No side effects during creation unless specifically asked.
- Running skill = permission recomputed at execution (not only at session start), per-tool idempotency, budget/rate caps, receipts, failure state.
- Submit human decision = existing `decisions.decide` with proof that session output is current; stale issue blocks confirm, session never self-executes.
- Export = outbox async, checksum/readback where possible, user-facing receipt only on verified success.
- Audit `task_created`, `task_reassigned`, `agent_assigned`, `agent_revoked`, `cowork_session_started`, `interview_answered`, `skill_executed`, `draft_artifact_reviewed`, `external_export_requested`, `external_export_verified`, `gate_decision_confirmed`, `gate_review_completed`, `project_closed`.

---

# 10. Veiligheid, AI-governance en persoonlijke verantwoordelijkheid

1. **Accountable human at every step:** named employee; human owner for each task; identifiable approver for gates. Agents do not accept delegation of legal/business decision liability.
2. **Scope on every call:** tenant, employee, role, permitted entity/BU/CC, source/document ACL, artifact classification, license/module flag.
3. **Four-eyes & SoD:** no submitter of a BU plan can independently accept it where policy requires review; Head override only business checks, not security, tenancy, SoD or hard financial invariants.
4. **Draft vs official:** AI output `DRAFT`; file review `REVIEWED_DRAFT`; Work route `APPROVED` only after human check + decision; G6 official after publication receipt.
5. **No autonomous data mutation:** agents can propose tasks/notes/plans; approved `draft`/`read` tools only, external writes policy gated. Text-to-SQL only on explicit user data query in approved chat path per ADR-14; no agent loop bypass.
6. **Grounding:** figures require evidence IDs, currency, date, metric version, input hash; unsupported claims explicitly marked and cannot satisfy hard gate evidence.
7. **Audit & Memory:** per-agent user context scoped, protected, optional governed memory proposals only; approval authority always human; session transcript retention policy; sensitive transcripts not pasted into external telemetry.
8. **Resilience:** session pause/resume, tool timeout, retries, conflict resolution, stale-input detection, status separated from execution and approval.
9. **DLP:** personal Drive export of confidential client, HR or SAP documents requires explicit tenant policy; default deny until configured. Never publish shareable open links by default.
10. **Data correctness:** all FY2027 month forecasts require full horizon; Qarnet actuals Oct 2026 cutoff; no synthetic-Nov/Dec-as-actual; scenario/optimizer output is preview until official integration.

---

# 11. Technische implementatie in afzonderlijke PR-fasen

| PR | Delivery | Gate / bewijs |
|---|---|---|
| 00 | Fix review blockers Step 01–09 die voor Work noodzakelijk zijn | Repo tests + DB/ACL/SoD proofs, baseline/target/G3/G5 version tieouts |
| 01 | Additive work ownership, step-detail contract, permissions | Tests voor named accountable, scope, historical steps |
| 02 | Project UI: Overview behouden; Process Steps + Step Workspace | Iedere W01-step detail bereikbaar, preview states correct, no extra dashboard |
| 03 | Task creation/reassignment; task-per-step + agents in people matrix | Concurrency, eligibility, SoD, no cross-tenant, audit chain |
| 04 | Personal Agent Instances + interview/skill registry adapters | User sponsor and tool policy, no implicit privilege gain |
| 05 | Task Cockpit cowork session; option → plan → interview → evidence | Human decision remains existing `decide()`; no bypass |
| 06 | Financial skill adapters and artifacts; verified engine receipts | Use existing real engines, unavailable labeled, no fabricated values |
| 07 | Governed Drive exports + DLP + failure/retry/revocation | Real connector authorized, checksum/metadata, audit verified |
| 08 | W01 G1–G6 E2E and history read-only, per-step audits | Independent reviewer sign-off; Spec 11 cutover prerequisites |

**Delivery gates** are ordered; do not move PR05 to production when PR00 `P0` is incomplete. Feature flags `work_step_workspace_v1`, `work_task_assignment_v1`, `work_person_agent_v1`, `work_cowork_v1`, `work_drive_export_v1` tenant-scoped and default disabled.

---

# 12. Verplichte acceptatietests (allemaal voorgesteld, niet uitgevoerd)

## 12.1 Project UI and process stages

| ID | Scenario | Verifieerbare verwachting |
|---|---|---|
| PS-001 | Existing Project Overview opens | Overview data unchanged, new tab doesn't hide history |
| PS-002 | Click every W01 `scope`/`scope_gate`/`collect`/`collect_gate`/`calculate`/`calculate_gate`/`challenge`/`challenge_gate`/`approval_gate`/`publish_gate` | Unique step detail and correct pinned template/iteration |
| PS-003 | Future step not started | Read-only preview with expected inputs; no active execute |
| PS-004 | Rework creates iteration 2 | Old iteration data/approvals remain immutable and individually reachable |
| PS-005 | Filter `Pending my approval` | Only reviewer-authorized currently open steps returned |
| PS-006 | Dashboard link / direct deep link | Preserves project/step context, authorized 404 otherwise |
| PS-007 | Completed project | Default Audit & Outcomes, no silent edits |
| PS-008 | View Financial Baseline card with missing forecast | `MISSING` and October 2026 cutoff explicitly labelled |
| PS-009 | Step with no AI support | Honest `Not configured`, no fake analysis |
| PS-010 | Task statuses in overview | Counts match server items exactly and do not double-count |

## 12.2 Tasks, people and personal agents

| ID | Scenario | Expected |
|---|---|---|
| TP-011 | Create task with eligible accountable person | Named owner, scope, event and idempotent ref persisted |
| TP-012 | Create task without accountable | Rejected or explicit routing state, not completable anonymously |
| TP-013 | Assign person from different tenant | Denied; no name/metadata leak |
| TP-014 | Person with only partial entity overlap | Denied when task needs full scope |
| TP-015 | Assign budgetowner self as independent reviewer | Denied by SoD policy |
| TP-016 | Double-submit same create idempotency key | Same task only; payload mismatch 409 |
| TP-017 | Concurrent reassign | Exactly one wins, loser receives version conflict |
| TP-018 | Reassign after evidence reviewed | Old review not carried as approved without policy check |
| TP-019 | Agent instance sponsor revoked | Running calls cease, no stale tool access |
| TP-020 | Personal agent tries broader scope | Denied at gateway and source ACL |
| TP-021 | Shared team agent works for two owners | Separate session context; no cross-owner answer leakage |
| TP-022 | Owner out of office / delegation | Named person and reason; accountability transfer explicit |
| TP-023 | Bulk tasks assigned | Each item has audit + distinct scope validation |
| TP-024 | Agent-created task suggestion | Draft only; human confirms before actual work item |
| TP-025 | Person's AI assigned to a step | Shows name/version/status and user sponsor; agent not A in RACI |

## 12.3 W01 finance/gates, AI cowork and artifacts

| ID | Scenario | Expected |
|---|---|---|
| WG-026 | G1 with checkbox only | Block until versioned Target Package checks pass |
| WG-027 | G2 missing BU | Can't pass without named authorized per-BU exception receipt |
| WG-028 | G3 uses working forecast instead of candidate | Hard failure; engine run must bind candidate hash |
| WG-029 | G4 changes budget line | New candidate version, invalidates obsolete G3/G5 evidence |
| WG-030 | G5 stale candidate or missing controller evidence | 409/blocked; no decision record |
| WG-031 | G5 human actor is agent | 403; no decision made |
| WG-032 | G6 canonical publish succeeds, consumer fails | Show PUBLISHED + DELIVERY_PENDING, idempotent retry |
| WG-033 | Select option only | No process transition, no approval evidence |
| WG-034 | Interview says Unknown for required amount | Not ready, agent asks/fails safely |
| WG-035 | Agent cites nonexistent revenue | Unsupported and never accepted as proof |
| WG-036 | Skill scenario not verified | Unavailable, no simulated success |
| WG-037 | Tool access revoked mid-session | Stop and surface permission error |
| WG-038 | User edits draft | Revision and diff, original trace retained |
| WG-039 | User confirms decision | Existing `decisions.decide` verifies SoD, rationale, sources and hashes |
| WG-040 | Human marks AI draft reviewed | No formal G5 approval automatically recorded |
| WG-041 | Generate Markdown + XLSX | Schema/amount/total/escaping, trace and review state |
| WG-042 | Drive policy denies restricted export | Internal draft safe, no external write |
| WG-043 | Upload fails | Status FAILED/RETRY, never Saved ✓ |
| WG-044 | Upload verified | Extern ID/target/version and event recorded |
| WG-045 | Same artifact exported twice | Idempotent external file semantics |
| WG-046 | Drive destination changed | Consent/policy rechecked, no cross-tenant write |
| WG-047 | Query restricted document via task AI | Denied, citations not leaked |
| WG-048 | Project is completed | All prior decisions and agent runs still auditable |
| WG-049 | Same source mutated after review | Existing package marked stale, cannot approve |
| WG-050 | Agent run failed | Task remains assigned to human, no state transition |

## 12.4 Operational, accessibility and customer journey

| ID | Scenario | Expected |
|---|---|---|
| OE-051 | Screen reader and keyboard in step rail | Semantic focus, accessible status text |
| OE-052 | Mobile Task Cockpit | Decision/AI/Files panels accessible, no hidden approval CTA |
| OE-053 | Active project with 300 tasks | Paginated server filtering, responsive UI and bounded payload |
| OE-054 | Multiple user sessions | Isolation of answers/agents/artifacts; no mixed writes |
| OE-055 | Work event outbox retry | No duplicate decision, task or export |
| OE-056 | Historical project from old FP&A UI | Exact old steps and audit accessible after cutover |
| OE-057 | Missing agent or service | Human can complete relevant manual work without fake AI status |
| OE-058 | Legacy deep links | Safe redirect or read-only archive with proper permissions |
| OE-059 | Identity/account deactivated | Agent automatically revoked, assignments escalated with named owner |
| OE-060 | Project closure with pending consumer failures | Audit states reflect incomplete downstream delivery |

**Test execution:** all 60 cases must be automated as unit/integration/e2e as appropriate, with run ID, build SHA, tenant fixture, actual outcome, artifact hash and reviewer. This spec defines tests, not execution proof.

---

# 13. Open-source reuse & licenses (verified public upstream, 13 Nov 2026)

| Upstream | License (public repository) | Decision / integration constraints |
|---|---|---|
| [`xyflow/xyflow`](https://github.com/xyflow/xyflow) | MIT | Optional stage/ownership graph; existing `Stages.tsx` remains usable without React Flow |
| [`clauderic/dnd-kit`](https://github.com/clauderic/dnd-kit) | MIT | Reuse if already installed for reordering tasks; no drag-to-approve |
| [`rjsf-team/react-jsonschema-form`](https://github.com/rjsf-team/react-jsonschema-form) | Apache-2.0 | Reuse for step forms and interview blueprints, with custom server validation |
| [`TanStack/table`](https://github.com/TanStack/table) | MIT | Headless tasks/evidence tables only if existing view needs it |
| [`statelyai/xstate`](https://github.com/statelyai/xstate) | MIT | Optional client state machines; NOT replacement for server Work runtime |
| [`agentskills/agentskills`](https://github.com/agentskills/agentskills) | Apache-2.0 code / CC-BY-4.0 docs | Portable skill descriptors; scan scripts; no untrusted execution |

Repo adoption checklist: exact upstream git SHA/tag, package license and third-party dependency SBOM, attribution notices, security advisories, ESM/build compatibility, tenant isolation and code audit. **No copy of proprietary Claude Cowork or SAP Joule interface/code**; imitate only general interaction patterns. No license advice overrides legal due diligence.

---

# 14. Kritische onafhankelijke review — problemen, correcties en openstaande blokkades

| ID | Severity | Bevinding / challenge | Verplichte correctie / bewijs |
|---|---|---|---|
| P10-R01 | CRITICAL | Vroegere projectoverzicht toont steps maar geen inhoud/detail | Step Workspace API/UI per pinned step, full W01 route coverage |
| P10-R02 | CRITICAL | Persoonlijke agent kan onbedoeld als accountable worden opgevat | `accountable_person_id` is human-only plus runtime assertion |
| P10-R03 | CRITICAL | Toewijzing gedeeltelijke entity-scope | Full-scope authorization on create, assign, read, execute |
| P10-R04 | CRITICAL | BU-owner mag niet eigen submission accepteren | SoD server-control with denial tests |
| P10-R05 | CRITICAL | G3/G5 vorige forecast kan certificeren in plaats van budget | Pinned BudgetCandidate run/receipt; test wrong hash |
| P10-R06 | CRITICAL | G1 targetpackage in huidige template ontbreekt | Versioned W01 template, migration contract, approval evidence |
| P10-R07 | CRITICAL | AI Cowork 'accept' wordt verward met 'approve' | Vier expliciete events/labels, independent human route |
| P10-R08 | CRITICAL | Agents kunnen via tools role grants omzeilen | Gateway per-call authority + scope + SoD check |
| P10-R09 | HIGH | Agent per persoon zou prompt/library forken | Instance from approved template, version pinned, no privilege elevation |
| P10-R10 | HIGH | Parallel BU submissions ontbreken in generieke runtime | Task-child workflow with deterministic join and named owners |
| P10-R11 | HIGH | G6 publicatie en consumer refresh gelijkgesteld | Three distinct statuses and consumer-level receipts |
| P10-R12 | HIGH | Per-step AI inzicht kan ongefundeerde cijfers tonen | Evidence/currency/vintage/metric hash + unsupported badge |
| P10-R13 | HIGH | Personale Drive export van restricted data | Default-deny DLP; tenant-owned storage preferred |
| P10-R14 | HIGH | Reassignment kan oude agentrechten achterlaten | Revoke/pause active session, revalidate live grants |
| P10-R15 | HIGH | Review histories kunnen verdwijnen na rework | Step-instance iteration immutable, event chain and diff |
| P10-R16 | HIGH | Eerdere fixes niet in `main` zichtbaar | Release NO-GO until merged tests + signed evidence |
| P10-R17 | MEDIUM | W02–W07 niet volledig per stap uitgewerkt | Generic renderer + honest `Not configured` fallback |
| P10-R18 | MEDIUM | Workflow screen te veel widgets | Progressive disclosure, 1–2 relevant widgets per decision only |
| P10-R19 | MEDIUM | User-to-agent connection onbeperkt doorlopende cost | Per-session model/tool budget, cancel/resume, quota visibility |
| P10-R20 | MEDIUM | Overdue/pending status verwarrend | Separate execution/review/approval/data statuses and counters |
| P10-R21 | HIGH | Drive receipt claim zonder echte upload | Verified external ID/metadata/checksum before `SYNCED` |
| P10-R22 | HIGH | Voltooide projecttransacties nog niet bewezen hash-complete | Audit manifest and independent E2E continuity test |

**Reviewbesluit:** SPEC **acceptabel als ontwerp na bovenstaande correcties**, implementatie **NO-GO** zolang P0-issues openstaan. De correcties zijn in de nieuwe contracts en schermvereisten opgenomen, **niet in live code doorgevoerd**. Er wordt geen test pass geclaimd.

---

# 15. Definition of Done & handoff naar Spec 11

1. Project Overview is behouden en iedere W01 process step heeft een gedocumenteerd, werkend en door `tenant+user+scope` afgeschermd detail.
2. Ieder step-detail toont businessdoel, actuele inputs, finance/AI analyses, alle open tasks, individuele accountable owners, approvals, deliverables, evidence en history.
3. Medewerkers kunnen per step tasks creëren en geautoriseerd toewijzen; agent per persoon is instance uit goedgekeurde template, nooit actor voor gate approval.
4. `Pending me`, `Pending others`, `Agent preparing`, `Awaiting approval`, `Approved`, `Blocked` zijn eerlijk en consistent.
5. Task Cockpit laat selectie → Work with AI → interview/skills/artifacts → human review → bestaande `decide()` toe zonder bypass.
6. Finance engines en Widget Registry worden hergebruikt met pinned inputrefs en onderscheid officieel/preview/unavailable.
7. Documenten lokaal governed opgeslagen; Drive-outbox verwerkt alleen geautoriseerde bestemmingen en toont feitelijke status.
8. W01 G1–G6, alle reviewfixes en individuele SoD-controls zijn door onafhankelijke tests bewezen.
9. Completed Project heeft immutable Audit & Outcomes, inclusief daadwerkelijk gevolgde publication/consumption events.
10. **Spec 11** is eigenaar van algemene Admin, governance, customer-journeyinspectie, legacy retirement en platform-wide go/no-go.

## Traceability-bronnen

**Bestaande documentbasis:** `FRONTIER_FINANCE_STEP_04_PROJECT_CREATION_WORK_ASSIGNMENT_SPEC_REVIEWED_v1.md`; Steps 05/06/07/08/09; `FRONTIER_FINANCE_TASK_COCKPIT_COWORK_AGENT_STUDIO_DRIVE_SYNC_SPEC_v1.md`; `FRONTIER_FINANCE_MASTER_FINAL_SPEC_ADMIN_JOURNEY_GOVERNANCE_v1.md`.

**Repo:** [`Projects.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/work/Projects.tsx), [`Stages.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/work/Stages.tsx), [`WorkFocus.tsx`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/frontend/components/work/WorkFocus.tsx), [`runtime.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/runtime.py), [`decisions.py`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/auto_ontology/server/work/decisions.py), [`W01_annual_budget.yaml`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f/modules/budgeting_fpa/processes/W01_annual_budget.yaml).

**External license proofs:** https://github.com/xyflow/xyflow ; https://github.com/clauderic/dnd-kit/blob/main/LICENSE ; https://github.com/rjsf-team/react-jsonschema-form/blob/main/LICENSE.md ; https://github.com/statelyai/xstate/blob/main/LICENSE ; https://github.com/agentskills/agentskills .
