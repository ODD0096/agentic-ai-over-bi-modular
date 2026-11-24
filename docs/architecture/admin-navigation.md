# Admin navigation — two levels, Governance with six destinations

Source: `docs/specs/Frontier_Finance_Governance_Master_Spec_and_Build_Prompts.md`, section 2 and PROMPT 01
(implemented 20 Nov 2026).

The sidebar (`frontend/components/admin/adminNav.ts`, drawn by `AdminShell.tsx`) has ten top-level groups. A group
with one destination is a plain link; a group with more is a button (`aria-expanded`, `aria-controls`) that opens
its destinations underneath. The group of the page on screen is open; the others open on demand. Arrow Up/Down,
Home and End move through the sidebar; Arrow Right/Left open and close a group. Sub-sections are page-level tabs
(`?tab=`), never a third sidebar level. On a narrow screen (≤ 760 px) the sidebar is a horizontal strip that scrolls
the current item into view.

```text
Overview
Modules              Modules · FP&A settings (legacy only) · Dashboards and access · Widgets · AI Cockpit
People & Identity    People · Accounts and invitations · Single sign-on
AI Studio            Agent Store · Tools · Skills · Prompts · Assistant
Work                 Processes · Work roles · Work policies · Work monitor
Predictions          (one destination: the prediction studio; starting a new prediction is an action there)
Data                 Sources and pipelines · Data & AI Flow Explorer · Daily data feed · Metrics · Connections
                     (unless environment-managed) · Zones · Tags · Rules · Sensitive data · Semantic input ·
                     Semantic compilation
Governance           Governance Overview · AI & Agent Governance · Model Governance · Quality & Evaluations ·
                     Monitoring & Observability · Audit & Controls
Adoption & Feedback  (one destination: Feedback)
Platform Settings    Brand · Design system · Import and export
```

## Route map, old → new

No route was removed. "Stable" means the URL is unchanged and now sits in another group.

| Old sidebar place | Old URL | New place | How |
|---|---|---|---|
| (top) Overview | `/admin` | Overview | stable |
| (top) Modules | `/admin/modules` | Modules → Modules | stable |
| (top) FP&A settings | `/admin/fpa` | Modules → FP&A settings (legacy flag only) | stable |
| (top) People | `/admin/people` | People & Identity → People | stable |
| (top) Dashboards and access | `/admin/dashboards` | Modules → Dashboards and access | stable |
| (top) Widgets | `/admin/widgets` | Modules → Widgets | stable |
| (top) AI Cockpit | `/admin/cockpit` | Modules → AI Cockpit (tab "AI Cockpit") | stable |
| (top) Morning brief | `/admin/morning-brief` | Modules → AI Cockpit → tab "Morning brief" | stable URL, no sidebar row; lights AI Cockpit |
| (top) Feedback | `/admin/feedback` | Adoption & Feedback | stable |
| (top) Brand | `/admin/brand` | Platform Settings → Brand | stable |
| (top) Design system | `/admin/design-system` | Platform Settings → Design system | stable |
| (top) Daily data feed | `/admin/data-feed` | Data → Daily data feed | stable |
| AI library → Agent Store | `/admin/agents` | AI Studio → Agent Store | stable |
| AI library → Tools | `/admin/tools` | AI Studio → Tools | stable |
| AI library → Skills | `/admin/skills` | AI Studio → Skills | stable |
| AI library → Prompts | `/admin/prompts` | AI Studio → Prompts | stable |
| AI library → AI refresh | `/admin/ai-refresh` | Governance → AI & Agent Governance → tab "AI Refresh" (`/admin/governance/ai-agents?tab=ai-refresh`) | **redirect**; same `AdminRefresh` screen, API and scheduler |
| Work → Processes, Work roles, Work policies, Work monitor | `/admin/processes`, `/admin/work-roles`, `/admin/work-policies`, `/admin/work-monitor` | Work → same | stable |
| Predictions → New predictions | `/settings/predictive` | Predictions | stable |
| Predictions → Governance and monitoring | `/settings/predictive/governance` | Governance → Model Governance (deep-linked from its tabs) | stable URL; lights Model Governance |
| Data operations → Sources and pipelines | `/admin/data-operations` | Data → Sources and pipelines | stable |
| Data operations → Data & AI Flow Explorer | `/admin/data-flow` | Data → Data & AI Flow Explorer | stable |
| Data → Metrics, Connections, Zones, Tags, Rules, Sensitive data, Semantic input, Semantic compilation | `/admin/metrics`, `/settings/{connections,zones,tags,rules,pii,semantic-input,semantic-compilation}` | Data → same | stable |
| Access → Accounts and invitations | `/settings/users` | People & Identity → Accounts and invitations | stable |
| Access → Single sign-on | `/settings/sso` | People & Identity → Single sign-on | stable |
| Access → Assistant | `/settings/agent-settings` | AI Studio → Assistant | stable |
| Access → Import and export | `/settings/import-export` | Platform Settings → Import and export | stable |

## New routes

| URL | Page | Tabs (`?tab=`) |
|---|---|---|
| `/admin/governance` | Governance Overview | — |
| `/admin/governance/ai-agents` | AI & Agent Governance | `controls`, `reviews`, `ai-refresh` |
| `/admin/governance/models` | Model Governance | `register`, `approvals`, `risk`, `backtesting` |
| `/admin/governance/quality` | Quality & Evaluations | `suites`, `cases`, `results`, `gates` |
| `/admin/governance/monitoring` | Monitoring & Observability | `executions`, `traces`, `cost`, `reliability` |
| `/admin/governance/audit` | Audit & Controls | `trail`, `policies`, `evidence`, `exceptions` |

The Governance pages are frames (PROMPT 01): each tab lists the existing screens that already cover it (AI Studio,
`/settings/predictive/governance`, `/tests`, Work, Data, the People audit) and shows an honest "Not built yet ·
NOT_VERIFIED" block for the rest. They show no health figure, count or status: those wait for the read-only
aggregators of PROMPT 02–07. The only embedded screen is AI Refresh, which is the existing `AdminRefresh` with its
own API (`/api/packs/admin/ai-refresh`).

Tests: `frontend/components/admin/adminNav.test.ts` (structure, six Governance items, old URLs reachable, active
group) and `e2e/tests/admin-nav.spec.ts` (expand state, keyboard, redirect, tabs, 390 px).
