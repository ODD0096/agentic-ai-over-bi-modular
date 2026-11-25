# Raw `fetch()` inventory (Phase 2 baseline)

This table records the 24 Nov 2026 baseline of 128 calls in 33 areas. On 25 Nov the application UI and browser helpers moved direct HTTP calls into services. ESLint checks the boundary across app components, shared components, features, hooks, contexts, and libraries.

The baseline also includes proxy routes and authentication transports. Those calls belong to the server and authentication boundaries. Some service adapters still accept a path from legacy callers and preserve their existing response handling. Convert those callers to named operations during the relevant feature slice.

| Area | Calls |
| --- | --- |
| `components/admin` | 33 |
| `components/chatPage` | 16 |
| `components/packs` | 14 |
| `components/eclRiskPage` | 8 |
| `lib/voice` | 7 |
| `components/testsPage` | 6 |
| `components/personal` | 5 |
| `app/login` | 3 |
| `components/canvas` | 3 |
| `app/dagster` | 2 |
| `auth/oauth-loopback.ts` | 2 |
| `components/budget` | 2 |
| `components/fpaCockpit` | 2 |
| `components/i18n` | 2 |
| `components/targets` | 2 |
| `lib/canvas` | 2 |
| `lib/chat` | 2 |
| `lib/server` | 2 |
| `auth/sso-token.ts` | 1 |
| `common/NavRail.tsx` | 1 |
| `components/automation` | 1 |
| `components/baseline` | 1 |
| `components/explorationPage` | 1 |
| `components/fpa` | 1 |
| `components/pluginsPage` | 1 |
| `components/tasks` | 1 |
| `components/work` | 1 |
| `lib/backendFetch.ts` | 1 |
| `lib/openui` | 1 |
| `lib/personal` | 1 |
| `lib/predict` | 1 |
| `lib/tenant` | 1 |
| `lib/work` | 1 |

## components/admin

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/admin/AdminBrand.tsx` | 92 | GET | `'/api/packs/admin/brand'` |
| `components/admin/AdminBrand.tsx` | 113 | PUT | `'/api/packs/admin/brand'` |
| `components/admin/AdminBrand.tsx` | 137 | POST | `'/api/packs/admin/brand/extract'` |
| `components/admin/AdminDataFeed.tsx` | 120 | GET | `'/api/packs/admin/data-feed'` |
| `components/admin/AdminDataFeed.tsx` | 141 | POST | `'/api/packs/admin/data-feed'` |
| `components/admin/AdminFeedback.tsx` | 38 | PUT | ``/api/packs/admin/ai-hub/feedback/${encodeURIComponent(item.message_id)}`` |
| `components/admin/AdminFeedback.tsx` | 99 | GET | ``/api/packs/admin/feedback${filter ? `` |
| `components/admin/AdminLibrary.tsx` | 117 | GET | `url` |
| `components/admin/AdminMetrics.tsx` | 89 | GET | `url` |
| `components/admin/AdminMetrics.tsx` | 235 | GET | `'/api/packs/admin'` |
| `components/admin/AdminModules.tsx` | 230 | GET | `url` |
| `components/admin/AdminModules.tsx` | 725 | GET | `'/api/harness/v1/sidekick/team'` |
| `components/admin/AdminModules.tsx` | 731 | GET | `'/api/admin/agents'` |
| `components/admin/AdminOverview.tsx` | 48 | GET | `'/api/packs/admin/overview'` |
| `components/admin/AdminRefresh.tsx` | 67 | GET | `'/api/packs/admin/ai-refresh'` |
| `components/admin/AdminRefresh.tsx` | 89 | POST | `'/api/packs/admin/ai-refresh'` |
| `components/admin/AgentDataRights.tsx` | 28 | GET | `'/api/admin/agents/data-objects'` |
| `components/admin/AgentDataRights.tsx` | 146 | GET | ``/api/admin/versions?${new URLSearchParams({ subject })}`` |
| `components/admin/AgentGovernance.tsx` | 137 | GET | `url` |
| `components/admin/AgentStudio.tsx` | 260 | GET | `url` |
| `components/admin/AgentStudio.tsx` | 1322 | PUT | `'/api/harness/v1/sidekick/settings'` |
| `components/admin/AgentStudio.tsx` | 1713 | PUT | `'/api/harness/v1/sidekick/settings'` |
| `components/admin/AiGovernance.tsx` | 94 | PUT | `url` |
| `components/admin/AiGovernance.tsx` | 111 | GET | `'/api/packs/admin/ai-hub'` |
| `components/admin/AiGovernance.tsx` | 505 | GET | ``/api/packs/admin/ai-hub/runs?${p.toString()}`` |
| `components/admin/flow/FlowExplorer.tsx` | 45 | GET | ``${API}${path}`` |
| `components/admin/ModuleWorkflows.tsx` | 401 | GET | `'/api/admin/processes/templates'` |
| `components/admin/ModuleWorkflows.tsx` | 406 | GET | ``/api/admin/modules/${encodeURIComponent(m)}/workflows`` |
| `components/admin/OrgAccounts.tsx` | 39 | GET | `'/api/packs/admin'` |
| `components/admin/OrgAccounts.tsx` | 40 | GET | `'/api/organisation/invitations'` |
| `components/admin/OrgAccounts.tsx` | 56 | POST | `'/api/organisation/invitations'` |
| `components/admin/OrgAccounts.tsx` | 69 | DELETE | ``/api/organisation/invitations?email=${encodeURIComponent(address)}`` |
| `components/admin/OrgAccounts.tsx` | 80 | DELETE | ``/api/organisation/members/${encodeURIComponent(userId)}`` |

## components/chatPage

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/chatPage/AgentGrid.tsx` | 39 | GET | `'/api/chat/sidekick/agents'` |
| `components/chatPage/AgentPicker.tsx` | 36 | PUT | `'/api/me/agent'` |
| `components/chatPage/AgentWorkspace.tsx` | 265 | POST | ``/api/chat/sidekick/messages/${encodeURIComponent(messageId)}/judge`` |
| `components/chatPage/ChatHome.tsx` | 33 | POST | `'/api/chat-suggestions'` |
| `components/chatPage/ChatSuggestions.tsx` | 58 | POST | `'/api/chat-suggestions'` |
| `components/chatPage/ChatView.tsx` | 357 | POST | `'/api/me/learn'` |
| `components/chatPage/ChatView.tsx` | 372 | POST | `'/api/i18n/to-english'` |
| `components/chatPage/ModelPicker.tsx` | 73 | GET | `'/api/ecl-dashboard/chat-models'` |
| `components/chatPage/oiu/OIUAnswer.tsx` | 208 | GET | ``/api/oiu/answer/${encodeURIComponent(messageId)}`` |
| `components/chatPage/oiu/stream.ts` | 17 | POST | `'/api/oiu/stream'` |
| `components/chatPage/OpenUIAnswer.tsx` | 202 | GET | ``/api/openui/answer/${encodeURIComponent(messageId)}`` |
| `components/chatPage/PinToDashboard.tsx` | 120 | GET | `url` |
| `components/chatPage/ProactivePrompts.tsx` | 29 | GET | `'/api/chat/sidekick/proactive'` |
| `components/chatPage/RateAnswer.tsx` | 32 | GET | ``/api/tests/answers/ratings?ids=${encodeURIComponent([...batch.keys()].join('` |
| `components/chatPage/RateAnswer.tsx` | 85 | PUT | ``/api/tests/answers/${encodeURIComponent(messageId)}/rating`` |
| `components/chatPage/VisualPicker.tsx` | 34 | PUT | `'/api/me/profile'` |

## components/packs

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/packs/Evidence.tsx` | 196 | GET | ``/api/datasources/documents/${encodeURIComponent(id)}/pages/${page}`` |
| `components/packs/ExportMenu.tsx` | 41 | GET | `'/api/packs/dashboards'` |
| `components/packs/ExportMenu.tsx` | 59 | POST | `'/api/packs/reports/schedules'` |
| `components/packs/ExportMenu.tsx` | 262 | GET | `'/api/packs/designed-decks'` |
| `components/packs/ExportMenu.tsx` | 276 | POST | `'/api/packs/designed-decks'` |
| `components/packs/PackAnalysis.tsx` | 450 | GET | `'/api/packs/dashboard-suggestions'` |
| `components/packs/PackAnalysis.tsx` | 466 | POST | `'/api/packs/dashboard-suggestions/refresh'` |
| `components/packs/ReportsView.tsx` | 82 | GET | `'/api/packs/designed-decks'` |
| `components/packs/ReportsView.tsx` | 95 | GET | `'/api/packs/reports'` |
| `components/packs/ReportsView.tsx` | 109 | GET | `url` |
| `components/packs/StylePicker.tsx` | 35 | GET | `'/api/packs/reports/prompts'` |
| `components/packs/StylePicker.tsx` | 139 | POST | `'/api/packs/reports/prompts'` |
| `components/packs/tiles.tsx` | 275 | GET | `url` |
| `components/packs/tiles.tsx` | 285 | GET | `url` |

## components/eclRiskPage

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/eclRiskPage/CustomDashboards.tsx` | 44 | GET | ``/api/ecl-dashboard/datasets?${q}`` |
| `components/eclRiskPage/CustomDashboards.tsx` | 61 | GET | `url` |
| `components/eclRiskPage/DashboardVersions.tsx` | 67 | GET | `url` |
| `components/eclRiskPage/EclRiskView.tsx` | 177 | GET | `url` |
| `components/eclRiskPage/ReportButton.tsx` | 135 | GET | ``/api/report/pptx?${qs}`` |
| `components/eclRiskPage/ReportButton.tsx` | 154 | GET | ``/api/ecl-dashboard/report/ai-deck/${id}/file`` |
| `components/eclRiskPage/ReportButton.tsx` | 166 | GET | ``/api/ecl-dashboard/report/ai-deck/${id}`` |
| `components/eclRiskPage/ReportButton.tsx` | 220 | POST | `'/api/ecl-dashboard/report/ai-deck'` |

## lib/voice

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/voice/arabic.ts` | 12 | POST | `'/api/i18n/translate'` |
| `lib/voice/arabic.ts` | 31 | POST | `'/api/i18n/dialect'` |
| `lib/voice/engines.ts` | 204 | POST | `'/api/ecl-dashboard/transcribe'` |
| `lib/voice/realtime/session.ts` | 67 | POST | `'/api/voice/session'` |
| `lib/voice/realtime/session.ts` | 78 | POST | ``/api/voice/session/${encodeURIComponent(id)}/end`` |
| `lib/voice/realtime/session.ts` | 85 | GET | ``/voice/greetings/${encodeURIComponent(voice)}/${slug}.wav`` |
| `lib/voice/realtime/useRealtimeVoice.ts` | 17 | GET | `'/api/voice/config'` |

## components/testsPage

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/testsPage/rubric.tsx` | 23 | GET | `'/api/tests/rubric/criteria'` |
| `components/testsPage/SkillTests.tsx` | 62 | GET | `'/api/tests/skill-evals'` |
| `components/testsPage/SkillTests.tsx` | 83 | POST | `'/api/tests/skill-evals/run'` |
| `components/testsPage/TestsView.tsx` | 84 | GET | `url` |
| `components/testsPage/UserCriteria.tsx` | 69 | GET | `url` |
| `components/testsPage/UserCriteria.tsx` | 248 | GET | `'/api/tests/rubric'` |

## components/personal

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/personal/MemoryNotice.tsx` | 20 | GET | ``/api/me/memories/${m.scope}/${m.id}`` |
| `components/personal/PersonalView.tsx` | 87 | GET | ``/api/me/${path}`` |
| `components/personal/PersonalView.tsx` | 120 | GET | `'/api/me/memories'` |
| `components/personal/PersonalView.tsx` | 756 | GET | `'/api/ecl-dashboard/report/ai-deck-agents'` |
| `components/personal/PersonalView.tsx` | 847 | GET | `'/api/ecl-dashboard/my-prompts'` |

## app/login

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `app/login/page.tsx` | 62 | GET | `'/api/auth/get-session'` |
| `app/login/page.tsx` | 125 | GET | `'/api/dev-login'` |
| `app/login/page.tsx` | 146 | POST | `'/api/dev-login'` |

## components/canvas

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/canvas/CanvasContext.tsx` | 200 | GET | ``/api/openui/answer/${encodeURIComponent(t.answer.message_id)}`` |
| `components/canvas/ExportMenu.tsx` | 54 | GET | ``/api/canvas/export?page=${pageId}&format=${format}&lang=${uiLang()}`` |
| `components/canvas/ExportsList.tsx` | 78 | GET | `'/api/exports'` |

## app/dagster

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `app/dagster/[[...path]]/route.ts` | 21 | GET | ``${PYTHON_API_URL}/api/data-operations/dagster/access`` |
| `app/dagster/[[...path]]/route.ts` | 64 | GET | ``${DAGSTER}${url.pathname}${url.search}`` |

## auth/oauth-loopback.ts

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `auth/oauth-loopback.ts` | 127 | GET | `url` |
| `auth/oauth-loopback.ts` | 169 | GET | `destination` |

## components/budget

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/budget/BudgetPanel.tsx` | 30 | GET | `url` |
| `components/budget/BudgetPanel.tsx` | 1266 | POST | ``/api/work/items/${encodeURIComponent(itemId)}/decision`` |

## components/fpaCockpit

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/fpaCockpit/ScenarioPanel.tsx` | 123 | GET | `API` |
| `components/fpaCockpit/ScenarioPanel.tsx` | 147 | POST | `API` |

## components/i18n

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/i18n/ArabicLayer.tsx` | 189 | POST | `'/api/i18n/translate'` |
| `components/i18n/ArabicLayer.tsx` | 224 | GET | `'/api/i18n/dict'` |

## components/targets

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/targets/TargetPanel.tsx` | 31 | GET | `url` |
| `components/targets/TargetPanel.tsx` | 1010 | POST | ``/api/work/items/${encodeURIComponent(itemId)}/decision`` |

## lib/canvas

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/canvas/api.ts` | 90 | GET | ``/api/canvas/${path}`` |
| `lib/canvas/api.ts` | 133 | GET | ``/api/canvas/token?page=${pageId}`` |

## lib/chat

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/chat/toolPick.ts` | 18 | GET | ``/api/chat/tools?lang=${lang === '` |
| `lib/chat/toolPick.ts` | 26 | PUT | `'/api/chat/tools'` |

## lib/server

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/server/connections.ts` | 37 | GET | ``${PYTHON_API_URL}/api/connections/source`` |
| `lib/server/connections.ts` | 54 | GET | ``${PYTHON_API_URL}/api/connections`` |

## auth/sso-token.ts

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `auth/sso-token.ts` | 112 | POST | `endpoint.url` |

## common/NavRail.tsx

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `common/NavRail.tsx` | 111 | GET | `'/api/work/items?scope=mine&include_done=false&limit=1'` |

## components/automation

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/automation/shared.tsx` | 10 | GET | ``/api/automations/${path}`` |

## components/baseline

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/baseline/BaselinePanel.tsx` | 29 | GET | `url` |

## components/explorationPage

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/explorationPage/nodes/nodeLibrary.ts` | 250 | GET | `nodeIconUrl` |

## components/fpa

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/fpa/api.ts` | 23 | GET | ``/api${path}`` |

## components/pluginsPage

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/pluginsPage/PluginsView.tsx` | 68 | GET | `url` |

## components/tasks

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/tasks/api.ts` | 7 | GET | ``/api/agent-tasks${path}`` |

## components/work

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `components/work/api.ts` | 112 | GET | ``/api${path}`` |

## lib/backendFetch.ts

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/backendFetch.ts` | 31 | GET | `target` |

## lib/openui

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/openui/stream.ts` | 12 | POST | `'/api/openui/stream'` |

## lib/personal

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/personal/usePersonal.ts` | 74 | GET | `'/api/me/profile'` |

## lib/predict

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/predict/api.ts` | 3 | GET | `url` |

## lib/tenant

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/tenant/server.ts` | 11 | GET | ``${PYTHON_API_URL}/api/tenancy/me`` |

## lib/work

| File | Line | Method | URL |
| --- | --- | --- | --- |
| `lib/work/relay.ts` | 18 | GET | ``${PYTHON_API_URL}${url.pathname}${url.search}`` |
