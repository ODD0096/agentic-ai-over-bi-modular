# Frontier Finance (Agentic AI over BI) — Roadmap: PoC → MVP → Scale

**As of:** 3 December 2026
**Source:** [ayoubse/Agentic-AI-over-BI](https://github.com/ayoubse/Agentic-AI-over-BI), `main` @ `952dbfd3` (last merge 2 Dec 2026), checked against GitHub on 3 Dec 2026.
**Dates:** delivered work carries its commit or merge date. Dates after 3 Dec 2026 are **indicative**: the repo sets an order of work, not dates.

The PoC ran from 6 Nov to 2 Dec 2026 and fixed 10 security findings, all 14 P0 and 25 of 27 P1 finance-engine defects. The MVP (automations) is partly delivered and runs to Feb 2027; code hardening runs alongside it; Scale follows from Mar to Jun 2027.

| Phase | Window | State |
| --- | --- | --- |
| PoC | 6 Nov – 2 Dec 2026 | Done: built, reviewed (11 Nov product review, 20 Nov engine reviews) and fixed |
| MVP: automations | Dec 2026 – Feb 2027 | Partly done: scheduled jobs, agent-prepared decisions, self-healing publication, Chief of Staff background runs |
| Code hardening | Dec 2026 – Mar 2027 | To be added |
| Scale | Mar – Jun 2027 | Planned: pilot, AI gateway, multi-server, security and operations, more modules |

## Timeline

Done = solid, in progress = active, planned = light, code hardening = marked. Dates after 3 Dec 2026 are indicative.

```mermaid
gantt
    title Frontier Finance: PoC → MVP → Scale
    dateFormat YYYY-MM-DD
    axisFormat %d %b
    tickInterval 2week

    section PoC (done)
    ECL Narrator PoC (Sahra Gulf Bank)               :done, p1, 2026-11-06, 2026-11-09
    Multi-tenant BI + Predictive Intelligence        :done, p2, 2026-11-08, 2026-11-11
    Security fixes, early P0 + Phase 0 (S1–S10)      :done, p3, 2026-11-09, 2026-11-12
    Trustworthy analyst (PR 3)                      :done, p4, 2026-11-12, 1d
    FP&A, Work platform, demo companies              :done, p5, 2026-11-11, 2026-11-18
    Cockpit screens, studios, harness state          :done, p6, 2026-11-18, 2026-11-21
    Engine reviews (14 P0, 27 P1, 3 P2)              :milestone, done, p7, 2026-11-20, 0d
    M0–M2 Variance fixes + WS4                       :done, p8, 2026-11-22, 1d
    M3–M4 Predictive fixes                           :done, p9, 2026-11-22, 2026-11-26
    M5–M6 Three-Statement fixes + WS5                :done, p10, 2026-11-25, 2026-11-27
    M7 Company Brain + deny-by-default access        :done, p11, 2026-11-26, 2026-11-28

    section MVP: automations
    Scheduled jobs (brief, refresh, feed, decks)     :done, m1, 2026-11-07, 2026-11-21
    Work - agent pre-work, decision packages          :done, m2, 2026-11-11, 1d
    Self-healing publication (PR 35, 70)              :done, m3, 2026-11-23, 2026-11-27
    Chief of Staff H3 modes and skills               :done, m4, 2026-11-27, 1d
    Chief of Staff H4 human collaboration            :done, m5, 2026-11-29, 1d
    H5 background runs + notification bell           :done, m6, 2026-12-01, 2026-12-03
    H5 rest - artifacts, PPTX versions, recovery      :active, m7, 2026-12-03, 2026-12-31
    Voice engine fixes (PR 83)                      :active, m8, 2026-12-01, 2026-12-18
    H4 rest - deep links, screen context              :m9, 2026-12-07, 2026-12-31
    Carry-over fixes from the PoC                    :m10, 2026-12-07, 2027-01-29
    M8 Nine FP&A workspaces                          :m11, 2026-12-07, 2027-02-26
    Strategic Planning P1 (PR 77)                   :m12, 2027-01-04, 2027-01-29
    H6 Memory, observability, evals                  :m13, 2027-01-04, 2027-02-26
    M9 Chief of Staff investigations + artifacts     :m14, 2027-01-11, 2027-02-26
    Playbooks + Slack/Teams/email delivery           :m15, 2027-02-01, 2027-02-26

    section Code hardening
    Code hardening items (to be added)               :crit, h1, 2026-12-07, 2027-03-31

    section Scale
    H7 Pilot and rollout                             :s1, 2027-03-01, 2027-03-31
    Production AI gateway                            :s2, 2027-03-01, 2027-03-31
    Multi-server readiness                           :s3, 2027-03-01, 2027-04-30
    Security programme                               :s4, 2027-04-01, 2027-05-31
    Operations - OTel, IaC, Helm, DR, air-gap         :s5, 2027-04-01, 2027-05-31
    Documents - PDF/OCR, multilingual                 :s6, 2027-04-01, 2027-05-31
    M10 Other finance modules                        :s7, 2027-05-03, 2027-06-30
```

## Phase 1 — Proof of Concept (6 Nov – 2 Dec 2026)

The PoC was built on a fork of NVIDIA Auto-Ontology (Apr – Oct 2026), which supplied the catalog, ingestion, semantic layer, text-to-SQL agent, connectors and MCP server. Everything below was added in the fork.

### What the PoC delivered

| Date | Delivered | Reference |
| --- | --- | --- |
| 6–8 Nov | ECL Narrator for the fictional Sahra Gulf Bank: IFRS 9 ECL dashboard, AI analysis per tile, OpenUI pages in chat, Arabic (right to left), voice mode, Opus 5.5 PowerPoint report with every figure checked, skills and skill tests | first commit `403bdb4f` |
| 8 Nov | Organisations (tenants) with isolated data; Azirra Basin Energy demo with six dashboards; Predictive Intelligence (discovery, governed models, approved forecasts) | `64cb0678`, `c25b0655` |
| 9 Nov | Custom dashboards on a 12-column grid; pin a chat visual to a dashboard | commits |
| 11 Nov | Product review by seven reviewers; first roadmap (seven phases); Work platform (work items, process runtime, gates, evidence, audit, Home cockpit) | `docs/review/` |
| 12–13 Nov | Budgeting & FP&A for Cedarline and Qarnet: W01 budget, W01S submissions with G2/G3 gates, Widget Studio, agent registry; chat renamed Chief of Staff; Nerava (nine source systems, 59 data tests) | PR #2, #3 |
| 15–17 Nov | FP&A V3 and Executive Overview for Nerava; Corvane FP&A cockpit (7 dashboards); product catalogue (9 modules, 52 features) | PR #5 |
| 18–20 Nov | Executive Overview V5, Performance & Variance, Forecast & Outlook, Scenario Planning; Predictive Admin V3; Agent Studio; Data Operations and Flow Explorer; nine FP&A workspace templates; Deep Agents + Postgres checkpointer | PR #6–#14 |
| 20 Nov | Independent reviews of the three finance engines: Variance 8 P0 + 11 P1; Predictive 2 P0 + 8 P1 + 3 P2; Three-Statement 4 P0 + 8 P1 | `docs/reviews/` |
| 21 Nov | Roadmap V3.1: engines first (M0–M10) with the Harness upgrade alongside (H0–H7) | `ROADMAP.md` |

### What was fixed, with the date of the fix

S = security and D/H/P = analyst, harness, platform (11 Nov review); VE/PF/TS = Variance, Predictive, Three-Statement engine reviews (20 Nov). PR numbers refer to `ayoubse/Agentic-AI-over-BI`.

| Date fixed | What was fixed | Finding | Evidence |
| --- | --- | --- | --- |
| 9 Nov | Chat and tile SQL run read-only through one SQL guard, with a row cap and a timeout | P0 | commits |
| 9 Nov | Signed user identity frontend–backend; organisation admins limited to their organisation | P0 | commits |
| 9 Nov | Business memories, metadata, people, groups, zones and display rates stay inside the organisation | P0 | commits |
| 9 Nov | Figure check compares sign, unit, scale, direction; four eyes on forecasting models in every mode | P0 | commits |
| 9 Nov | Calls to the model proxy and the deck runner carry a bearer token | P0 | commits |
| 10 Nov | Background jobs survive restarts and replicas; AI refresh leases; AI budget per organisation | — | commits |
| 10 Nov | Forecasts: calendar months, real leakage checks, pinned refits, atomic runs | — | commits |
| 11 Nov | Chat no longer errors on a non-data question without a matching document | review bug | `69ba8b65` |
| 11 Nov | Arabic dictionary needs a session and belongs to one organisation (was public) | S1 | Phase 0.1 |
| 11 Nov | Login destination checked; security headers: CSP with nonce, frame protection, HSTS | S2, S9 | Phase 0.2 |
| 11 Nov | Organisation boundary in the frontend: admin endpoints, analytics, prompts, answer pages | S3, S7 | Phase 0.3 |
| 11 Nov | Every backend route knows its caller and organisation; requests without a signed identity get 401 | S4, S5 | Phase 0.4 |
| 11 Nov | Credentials encrypted at rest, sign-in token audience checked, password-less sign-in off by default | S6, S8, S10 | Phase 0.5 |
| 11 Nov | CI on every branch (publishing workflows kept, decision D-F) | P3 | Phase 0.6 |
| 12 Nov | A data question is recognised from the organisation's own vocabulary | D1, H4 | PR #3 |
| 12 Nov | One metric registry: 26 versioned metrics, approval, conflict report | D2, D9, D10 | PR #3 |
| 12 Nov | Every chat answer checked strictly (sign, unit, scale) and the result shown | D3, D4, D5 | PR #3 |
| 12 Nov | SEC peer companies anonymised as Peer A, Peer B … | — | PR #2 |
| 18 Nov | Chat SQL through `Gateway.invoke`; turns, budgets, slots, idempotency shared in Postgres; typed document-search outcomes | H1, H2, H3, H6 | commits |
| 22 Nov | Independent finance test baseline: fixture and goldens; every P0 reproduced before fixing | M0 | PR #18 |
| 22 Nov | Export routes: anonymous request gets 401; route coverage for voice, agent data and versions routes | — | PR #19, #21 |
| 22 Nov | One scope and the right units on Performance & Variance | VE-P0-01, -05, -06 | PR #22 |
| 22 Nov | A missing comparison is shown as missing, never as Budget or zero | VE-P0-03, -04, -07 | PR #23 |
| 22 Nov | Honest checks in the Variance Investigation | VE-P0-02, -08 | PR #24 |
| 22 Nov | One variance result for dashboard, workspaces and agents (M1 complete) | M1 exit | PR #25 |
| 22 Nov | Variances compare with the Last Approved Forecast; materiality per organisation | VE-P1-01, -03 | PR #26 |
| 22 Nov | Unexplained part marked; missing input shown as n/a; volumes by days | VE-P1-02, -07, -08 | PR #27 |
| 22 Nov | An out-of-date AI analysis says so and cannot be signed off | VE-P1-04, -06 | PR #28 |
| 22 Nov | Versioned variance cases, the WS4 worklist and case review | VE-P1-03, -05 | PR #29, #30 |
| 22 Nov | Accepted variance cases become certified Company Brain facts (M2 complete) | M2 exit | PR #31 |
| 22 Nov | A model version runs only under its own specification | PF-P0-01 | PR #32 |
| 22 Nov | A monthly average target is the average over the days observed | PF-P0-02 | PR #33 |
| 23 Nov | M3 finished as the review specifies | PF-P0-01, -02 | PR #34 |
| 23 Nov | Forecast publication is a visible state, retried, never swallowed | PF-P1-04 | PR #35 |
| 23 Nov | A missing measurement is not a pass | PF-P1-03, -06 | PR #36 |
| 23 Nov | The evidence behind forecast ranges is stated and required | PF-P1-02 | PR #37 |
| 23 Nov | Driver train/serve parity; business forecast cutoff; explicit target scope | PF-P1-01, -05, -08 | PR #39–#41 |
| 24 Nov | Company forecasts follow the FP&A scope | PF-P1-07 | PR #43 |
| 25 Nov | Approved forecasts as Brain facts; official run from the Forecasts screen; publication reconciled with the warehouse | M4 exit, PF-P1-04 | PR #44–#46 |
| 25 Nov | Model artifact integrity before loading; experiment restart recovery; predictive routes under the FP&A scope | PF-P2-01, -02, -03, PF-P1-07 | FF-PF-15/16/17 |
| 25 Nov | Group figures need a group-wide FP&A scope (no group leak to BU roles) | TS-P0-01 | PR #47 |
| 25 Nov | An incomplete opening balance sheet stops the plan (missing is not zero) | TS-P0-02 | PR #48 |
| 25 Nov | The group plan is net of governed intercompany rules | TS-P0-03 | PR #49 |
| 25 Nov | A released plan keeps its exact input (M5 complete) | TS-P0-04 | PR #50 |
| 25 Nov | Currency translation (P&L average, BS closing) and workforce weights | TS-P1-01, -02 | PR #51 |
| 25 Nov | Input-hash cache and result status | TS-P1-03, -04, -05 | PR #52 |
| 25 Nov | Predictive input link and plan selection; typed plan read for the Chief of Staff | TS-P1-06, -07, -08 | PR #53, #55 |
| 25–26 Nov | WS5 Forecast / Latest Estimate workspace; released outlook in the Company Brain; Corvane on the engine (M6 complete) | M6 exit | PR #57–#60 |
| 26 Nov | Module access deny-by-default: named people and functions, CFO and org admin exceptions | B-04 | PR #64 |
| 26 Nov | Typed Brain objects; idempotent, checksummed publication outbox; `brain.read` for the Chief of Staff | B-01, B-02, B-03 | PR #61, #69, #70 |
| 26 Nov | Driver analysis names its drivers; out-of-date analyses rewritten on open | — | PR #63 |
| 26 Nov | Refinery chart: no forecast of the crude unit on the two-unit total | — | PR #68 |
| 26 Nov | Forecast model information read from the governed engine, not the 19 Nov demo run | — | PR #71 |
| 27 Nov | One certified fact across WS4, WS5, Performance dashboard and Chief of Staff (stale and conflict states) | B-05 | PR #72 |
| 29 Nov | Harness capability lists include `work.decisions.read` | H4-02 | PR #81 |
| 1 Dec | A Chief of Staff answer is kept when the listener left, even without a notifier | H5-01 | PR #85 |

## Phase 2 — MVP: automations (Dec 2026 – Feb 2027)

The MVP turns the PoC into work that runs on its own: scheduled jobs, agents that prepare decisions, publication that repairs itself, and a Chief of Staff that works in the background. Approvals stay with named people throughout.

### Automations already delivered

| Date | Automation | Reference |
| --- | --- | --- |
| 7 Nov | Agent tasks with tools and scheduled automations in the ECL Narrator | `79a74645`, `283585ce` |
| 10 Nov | Decks and reports from a chat question; background jobs that survive restarts; AI refresh with leases | commits |
| 11 Nov | Work platform: processes from templates; an agent prepares the decision package, every claim checked against evidence; named people decide gates | `docs/work/STATUS.md` |
| 12 Nov | Automations area with Reports: weekly PowerPoint decks on a schedule | commit |
| 13 Nov | Daily data feed: each company's source systems get a business day loaded into the warehouse (demo tool) | Admin → Daily data feed |
| 18–20 Nov | Executive Morning brief; Automations page listing every platform job (Morning brief, AI refresh, daily data refresh, weekly decks) with last and next run; Corvane daily refresh through the whole pipeline; Dagster orchestration tab (not yet verified in the browser) | commits |
| 23 Nov | Forecast publication retried automatically, its state visible | PR #35 |
| 26 Nov | Company Brain publication outbox: idempotent, checksummed, retried, reprocessable | PR #70 |
| 27 Nov | Chief of Staff picks how to answer: DIRECT certified reads (no model), AI_FUNCTION draft commentary, WORKFLOW pointers; skills selected per task and version-pinned | PR #73–#76 |
| 29 Nov | Chief of Staff asks contextual questions once and records answers; lists the person's own Work decisions with a link to decide in Work | PR #78–#82 |
| 1–2 Dec | Chief of Staff runs continue in the background, are stored, then announced; in-app notification bell | PR #84–#86 |

### MVP work planned

| MVP item | Scope (as documented in the repo) | Source | Status | Indicative timing |
| --- | --- | --- | --- | --- |
| H5 remainder | Artifacts tab per conversation; Opus 5.5 PPTX as a versioned artifact; recovery after a backend restart | ROADMAP H5 | In progress | Dec 2026 |
| Voice engine | Fix the seven problems of the 29 Nov test round | PR #83 (open) | In progress | Dec 2026 |
| H4 remainder | Deep link from a paused run to its Workspace; server-validated screen context | ROADMAP H4 | Planned | Dec 2026 |
| M8 FP&A workspaces | All nine workspaces startable and working end to end (today only WS5 starts from the wizard) | ROADMAP §8 | Planned | Dec 2026 – Feb 2027 |
| Strategic Planning P1 | Four-stage target setting, framework controls, planning workroom | PR #77 (open) | Planned | Jan 2027 |
| H6 | Opt-in personal memory; audit, OpenTelemetry and MLflow traces; versioned eval suite | ROADMAP H6 | Planned | Jan – Feb 2027 |
| M9 Chief of Staff | AGENT mode for investigations; Company Brain-first tools; verified editable PPTX; background tasks | ROADMAP §9 | Planned | Jan – Feb 2027 |
| Playbooks and delivery | Scheduled work on registered metrics and verified queries only (no new SQL); delivery to Slack, Teams, email | Old roadmap 6.1, 6.2; decision D-B | Planned | Feb 2027 |

### Open items carried over from the PoC

| Open item | Effect today | Planned fix (per repo) |
| --- | --- | --- |
| Variance P1 not closed: VE-P1-10 deferred; VE-P1-09 not recorded as closed | Small presentation and test gaps | Later M2 slice (V-08) |
| Elimination larger than the counterparty balance is accepted (FF-V-00-N1) | Group payables can be understated | To be scheduled |
| Physical rates not weighted by production days | A shutdown month weighs like any other | Data contract: production-day source |
| Driver model in production trained on drivers' future values | Looks better in testing than in use | Next retraining and approval |
| Models approved before 23 Nov may have 80% ranges outside ±10 points | Do not use narrow ranges for headroom decisions | Next retraining and approval |
| Executive Overview "EBITDA forecast, FY" reads warehouse `plan_version`, not the certified WS5 outlook | Two forecast figures can differ | Owner decision |
| AI text and KPIs rounded differently | Same figure shown two ways | M2 precision step |
| Every source change makes a certified fact STALE | Re-approvals around close | Owner decision on materiality |
| Reforecast threshold fixed at ±5% EBITDA | Not a setting in Admin | Owner decision, then a setting |
| RAG, cross-module search and artifact downloads not tied to module access | Access enforced on main channels only | M7 B-01/B-05, M9 artifacts |
| Joint-venture fields: gross or working-interest basis not stated | Lifting cost can mean different things | Data contract with source owner |

## Code hardening

> **To be completed.** Add the code hardening items, their window and owner in the table below.

| # | Hardening item | Area | Start | End | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |

**For reference — hardening items already documented in the repo** (from the 11 Nov product review and the Implementation Ledger; check each against the current code before adding it above):

| Documented item | Where | State in docs |
| --- | --- | --- |
| 89 unpooled database connects; 4–5 concurrent conversations reach the 100-connection limit | Review §9 | Open at 11 Nov |
| About 140 schema statements run at first use, outside Alembic | Review §9 | Open at 11 Nov |
| Approval and its audit row written on separate connections, no status guard | Review P5 | Open at 11 Nov |
| Unknown database name closes every warehouse pool mid-query (suspected) | Review P6 | Open at 11 Nov |
| About 100 environment variables read but not documented | Review P7 | Open at 11 Nov |
| Uploads read fully before the size check; sensitivity tags not enforced in answers | Review P8 | Open at 11 Nov |
| No frontend unit tests; e2e not run in CI; visual baselines only on macOS | Review §9; Ledger open risks | Open |
| About 1,700 files lack a licence header (licensing test fails) | Ledger open risks | Owner decision |

## Phase 3 — Scale (Mar – Jun 2027)

Scale starts after the MVP gates pass: trusted finance facts (M7), H1–H6 evaluation gates and the code hardening items. The repo marks these as target contracts, not yet built.

| Scale item | Scope (as documented in the repo) | Source | Indicative timing |
| --- | --- | --- | --- |
| H7 Pilot and rollout | Ten user journeys end to end, rollout flags, access migration, negative tests, performance, rollback plan | ROADMAP H7 | Mar 2027 |
| Production AI gateway | Direct model APIs behind a gateway: real token counts, failover, per-organisation keys; Claude CLI proxy for development only | Decision D-A; review P1 | Mar 2027 |
| Multi-server readiness | Connection pooling, shared state for chat and harness, durable workers, model files on shared storage | Review §9; old Phase 4 | Mar – Apr 2027 |
| Security programme | Threat model, ISO/IEC control matrix, agent sandbox runtime with threat tests, AI provider admin with sealed secrets | `docs/security`; outline P2, P5 | Apr – May 2027 |
| Operations | OpenTelemetry, OpenTofu/IaC, adapted Helm chart, disaster-recovery drill, air-gapped install; separate product-analytics and telemetry stores | `docs/operations`; outline P7–P9 | Apr – May 2027 |
| Documents and language | PDF/OCR ingestion with page-level claims; multilingual retrieval and Arabic if it is a launch requirement | Outline P3; decision D-D | Apr – May 2027 |
| M10 Broader modules | Certified Brain contracts and access gates for Cash & Treasury, Record-to-Report, Procure-to-Pay, Cost & Profitability, Revenue, Risk, Oil & Gas extensions | ROADMAP §9 | May – Jun 2027 |

## Owner decisions still open

| Decision | Question | Affects |
| --- | --- | --- |
| Official executive forecast | Should the Executive Overview show the certified WS5 outlook or the warehouse `plan_version`? | MVP carry-over |
| Materiality for certified facts | Keep a fact certified when a source change is below materiality? | MVP carry-over |
| Reforecast threshold | Keep ±5% EBITDA, and make it a setting? | M8 WS5 |
| Production AI runtime (D-A) | Direct API gateway in production, CLI proxy for development only? | Scale |
| Arabic at launch (D-D) | Is Arabic a launch requirement? | Scale / MVP |
| Upstream relationship (D-F) | Keep NVIDIA publishing workflows, security contact and licence headers? | Code hardening |
