// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { pythonApiUrl } from './env';

/**
 * The one place that says where and how the backend is reached. Switching API version or host is a change here, not in a
 * component or a service.
 */
export const API = {
	/** The version the backend serves. Today its URLs carry no version segment, see `versionedPaths`. */
	version: 'v1',
	/** Flip to true when the backend serves `/api/<version>/...`; every service path then gains the segment at once. */
	versionedPaths: false,
	/** The Next route handlers (the BFF), same origin as the page. */
	browserBase: '/api',
} as const;

/** The path with the API version applied, when the backend is versioned. */
export const apiPath = (path: string): string => {
	const clean = path.replace(/^\/+/, '');
	return API.versionedPaths ? `${API.version}/${clean}` : clean;
};

const isServer = typeof window === 'undefined';

/** Base URL for the current runtime: the Python API from a server, the BFF from a browser. */
export const apiBaseUrl = (): string => (isServer ? `${pythonApiUrl()}/api` : API.browserBase);

const enc = encodeURIComponent;

/**
 * Every endpoint a service calls, written once. A service never spells a URL; it asks for one here, so a path change (or the
 * move to a versioned API) is an edit to this map. Paths have no leading slash: the client joins them to its base URL.
 */
export const endpoints = {
	adminFeedback: {
		list: () => apiPath('packs/admin/feedback'),
		triage: (messageId: string) => apiPath(`packs/admin/ai-hub/feedback/${enc(messageId)}`),
	},
	tags: {
		list: () => apiPath('tags'),
		byId: (tagId: string) => apiPath(`tags/${tagId}`),
		targets: (tagId: string) => apiPath(`tags/${tagId}/targets`),
		target: (tagId: string, type: string, itemId: string) =>
			apiPath(`tags/${tagId}/targets/${type}/${itemId}`),
	},
	zones: {
		list: () => apiPath('zones'),
		byId: (zoneId: string) => apiPath(`zones/${zoneId}`),
		status: (zoneId: string) => apiPath(`zones/${zoneId}/status`),
	},
	owners: {
		list: () => apiPath('owners'),
	},
	connections: {
		list: () => apiPath('connections'),
		source: () => apiPath('connections/source'),
		test: () => apiPath('connections/test'),
		byName: (database: string) => apiPath(`connections/${enc(database)}`),
		ssoFederation: (database: string) => apiPath(`connections/${enc(database)}/sso-federation`),
	},
	analytics: {
		list: () => apiPath('analytics'),
	},
	groups: {
		list: () => apiPath('groups'),
		byId: (groupId: string) => apiPath(`groups/${groupId}`),
	},
	apiTokens: {
		list: () => apiPath('api-tokens'),
		byId: (id: string) => apiPath(`api-tokens/${enc(id)}`),
	},
	invitations: {
		list: () => apiPath('invitations'),
		reset: () => apiPath('invitations/reset'),
		accept: (token: string) => apiPath(`invitations/${enc(token)}/accept`),
		byId: (id: string) => apiPath(`invitations/${enc(id)}`),
	},
	customAnalyses: {
		list: () => apiPath('custom-analyses'),
		validate: () => apiPath('custom-analyses/validate'),
		byId: (id: string) => apiPath(`custom-analyses/${enc(id)}`),
	},
	pqlAnalyses: {
		list: () => apiPath('pql-analyses'),
		byId: (id: string) => apiPath(`pql-analyses/${enc(id)}`),
	},
	modelInterchange: {
		export: () => apiPath('model/export'),
		import: () => apiPath('model/import'),
	},
	sso: {
		providers: () => apiPath('sso-providers'),
		discovery: () => apiPath('sso-discovery'),
	},
	tenancy: {
		accounts: () => apiPath('tenancy/accounts'),
	},
	rules: {
		list: () => apiPath('rules'),
		byId: (ruleId: string) => apiPath(`rules/${ruleId}`),
	},
	search: {
		global: () => apiPath('search/global-search'),
		globalCount: () => apiPath('search/global-search/count'),
	},
	sqlAttributes: {
		list: () => apiPath('sql-attributes'),
		byId: (id: string) => apiPath(`sql-attributes/${enc(id)}`),
		validate: () => apiPath('sql-attributes/validate'),
		descriptionSuggestion: (id: string) =>
			apiPath(`sql-attributes/${enc(id)}/description-suggestion`),
	},
	terms: {
		list: () => apiPath('terms'),
		byId: (id: string) => apiPath(`terms/${enc(id)}`),
		columnAttributes: (id: string) => apiPath(`terms/${id}/column-attributes`),
		columnAttribute: (termId: string, attributeId: string) =>
			apiPath(`terms/${enc(termId)}/column-attributes/${enc(attributeId)}`),
		sqlAttributes: (id: string) => apiPath(`terms/${id}/sql-attributes`),
	},
	datasources: {
		databases: () => apiPath('datasources/dbs'),
		documents: () => apiPath('datasources/documents'),
		schemas: (databaseId: string) => apiPath(`schemas/${databaseId}`),
		tables: (schemaId: string) => apiPath(`tables/${schemaId}`),
		columns: (tableId: string) => apiPath(`columns/${tableId}`),
		node: (nodeId: string) => apiPath(`nodes/${nodeId}`),
	},
	settings: {
		prompts: () => apiPath('custom-prompts'),
		prompt: (id: string) => apiPath(`custom-prompts/${enc(id)}`),
		acronyms: () => apiPath('acronyms'),
		acronym: (id: string) => apiPath(`acronyms/${enc(id)}`),
		semanticCompilation: () => apiPath('configurations/semantic-compilation'),
		semanticCompilationStatus: () => apiPath('semantic-compilation/status'),
		semanticCompilationReset: () => apiPath('semantic-compilation/reset'),
		distinctValueProbing: () => apiPath('configurations/distinct-value-probing'),
		piiDetection: () => apiPath('configurations/pii-detection'),
		visualization: () => apiPath('configurations/visualization'),
		sqlQueryTimeout: () => apiPath('configurations/sql-query-timeout'),
	},
	conversations: {
		list: () => apiPath('conversations'),
		byId: (id: string) => apiPath(`conversations/${enc(id)}`),
		messages: (id: string) => apiPath(`conversations/${enc(id)}/messages`),
		sidekick: (id: string) => apiPath(`chat/sidekick/conversations/${enc(id)}`),
	},
	chat: {
		completions: () => apiPath('chat/completions'),
		watch: () => apiPath('chat/watch'),
		cancel: () => apiPath('chat/cancel'),
		sidekickAnswer: (threadId: string) => apiPath(`chat/sidekick/${enc(threadId)}/answer`),
	},
	exploration: {
		edges: () => apiPath('exploration/edges'),
		graph: () => apiPath('exploration/graph'),
		semanticGraph: () => apiPath('exploration/semantic-graph'),
		tableZones: () => apiPath('exploration/tables/zones'),
		tableDetails: (tableId: string) => apiPath(`exploration/tables/${tableId}/details`),
		termDetails: (termId: string) => apiPath(`exploration/terms/${termId}/details`),
		columnDetails: (columnId: string) => apiPath(`exploration/columns/${columnId}/details`),
		columnAttributeDetails: (attributeId: string) =>
			apiPath(`exploration/column-attributes/${attributeId}/details`),
		sqlAttributeDetails: (attributeId: string) =>
			apiPath(`exploration/sql-attributes/${attributeId}/details`),
		sqlDetails: (sqlId: string) => apiPath(`exploration/sql/${sqlId}/details`),
		termPath: (termId: string, otherTermId: string) =>
			apiPath(`exploration/terms/${termId}/path/${otherTermId}`),
		nodeRelationships: (nodeId: string) => apiPath(`exploration/nodes/${nodeId}/relationships`),
	},
} as const;

/** Browser routes used by services that expose the original HTTP response. */
export const legacyEndpoints = {
	voice: {
		getConfig: () => `${API.browserBase}/voice/config`,
		startSession: () => `${API.browserBase}/voice/session`,
		endSession: (id: string | number) =>
			`${API.browserBase}/voice/session/${encodeURIComponent(id)}/end`,
		getGreeting: (voice: string | number, slug: string | number) =>
			`/voice/greetings/${encodeURIComponent(voice)}/${slug}.wav`,
		transcribe: () => `${API.browserBase}/ecl-dashboard/transcribe`,
	},
	translation: {
		translate: () => `${API.browserBase}/i18n/translate`,
		adaptDialect: () => `${API.browserBase}/i18n/dialect`,
		toEnglish: () => `${API.browserBase}/i18n/to-english`,
		getDictionary: () => `${API.browserBase}/i18n/dict`,
	},
	profile: {
		get: () => `${API.browserBase}/me/profile`,
		listMemories: () => `${API.browserBase}/me/memories`,
		changeMemory: (scope: string | number, id: string | number) =>
			`${API.browserBase}/me/memories/${scope}/${id}`,
		learn: () => `${API.browserBase}/me/learn`,
		saveAgent: () => `${API.browserBase}/me/agent`,
	},
	answerUi: {
		streamOpenUi: () => `${API.browserBase}/openui/stream`,
		getOpenUiAnswer: (messageId: string | number) =>
			`${API.browserBase}/openui/answer/${encodeURIComponent(messageId)}`,
		streamOiu: () => `${API.browserBase}/oiu/stream`,
		getOiuAnswer: (messageId: string | number) =>
			`${API.browserBase}/oiu/answer/${encodeURIComponent(messageId)}`,
	},
	creditRisk: {
		listReportAgents: () => `${API.browserBase}/ecl-dashboard/report/ai-deck-agents`,
		listPrompts: () => `${API.browserBase}/ecl-dashboard/my-prompts`,
		exportReport: (query: string | URLSearchParams) =>
			`${API.browserBase}/report/pptx?${query}`,
		downloadDeck: (id: string | number) =>
			`${API.browserBase}/ecl-dashboard/report/ai-deck/${id}/file`,
		getDeck: (id: string | number) => `${API.browserBase}/ecl-dashboard/report/ai-deck/${id}`,
		startDeck: () => `${API.browserBase}/ecl-dashboard/report/ai-deck`,
		listDatasets: (query: string | URLSearchParams) =>
			`${API.browserBase}/ecl-dashboard/datasets?${query}`,
	},
	chatTools: {
		list: (language: string | number) => `${API.browserBase}/chat/tools?lang=${language}`,
		save: () => `${API.browserBase}/chat/tools`,
	},
	canvas: {
		getCollaborationToken: (pageId: string | number) =>
			`${API.browserBase}/canvas/token?page=${pageId}`,
		listExports: () => `${API.browserBase}/exports`,
		exportPage: (pageId: string | number, format: string | number, language: string | number) =>
			`${API.browserBase}/canvas/export?page=${pageId}&format=${format}&lang=${language}`,
	},
	reports: {
		listPrompts: () => `${API.browserBase}/packs/reports/prompts`,
		listDesignedDecks: () => `${API.browserBase}/packs/designed-decks`,
		list: () => `${API.browserBase}/packs/reports`,
		createSchedule: () => `${API.browserBase}/packs/reports/schedules`,
	},
	dashboards: {
		listSuggestions: () => `${API.browserBase}/packs/dashboard-suggestions`,
		refreshSuggestions: () => `${API.browserBase}/packs/dashboard-suggestions/refresh`,
		list: () => `${API.browserBase}/packs/dashboards`,
	},
	documents: {
		getPage: (documentId: string | number, page: string | number) =>
			`${API.browserBase}/datasources/documents/${encodeURIComponent(documentId)}/pages/${page}`,
	},
	signIn: {
		getSession: () => `${API.browserBase}/auth/get-session`,
		getDemoAccounts: () => `${API.browserBase}/dev-login`,
	},
	admin: {
		getDashboardAdmin: () => `${API.browserBase}/packs/admin`,
		listInvitations: () => `${API.browserBase}/organisation/invitations`,
		revokeInvitation: (email: string | number) =>
			`${API.browserBase}/organisation/invitations?email=${encodeURIComponent(email)}`,
		removeMember: (userId: string | number) =>
			`${API.browserBase}/organisation/members/${encodeURIComponent(userId)}`,
		listProcessTemplates: () => `${API.browserBase}/admin/processes/templates`,
		getModuleWorkflows: (moduleId: string | number) =>
			`${API.browserBase}/admin/modules/${encodeURIComponent(moduleId)}/workflows`,
		getAiRefresh: () => `${API.browserBase}/packs/admin/ai-refresh`,
		getOverview: () => `${API.browserBase}/packs/admin/overview`,
		getSidekickTeam: () => `${API.browserBase}/harness/v1/sidekick/team`,
		listAgents: () => `${API.browserBase}/admin/agents`,
		getDataFeed: () => `${API.browserBase}/packs/admin/data-feed`,
		getBrand: () => `${API.browserBase}/packs/admin/brand`,
		extractBrand: () => `${API.browserBase}/packs/admin/brand/extract`,
		saveSidekickSettings: () => `${API.browserBase}/harness/v1/sidekick/settings`,
		listAgentDataObjects: () => `${API.browserBase}/admin/agents/data-objects`,
		listVersions: (query: string | URLSearchParams) =>
			`${API.browserBase}/admin/versions?${query}`,
		getAiGovernance: () => `${API.browserBase}/packs/admin/ai-hub`,
		listAiRuns: (filters: string | number) =>
			`${API.browserBase}/packs/admin/ai-hub/runs?${filters}`,
	},
	workItems: {
		submitDecision: (itemId: string | number) =>
			`${API.browserBase}/work/items/${encodeURIComponent(itemId)}/decision`,
		getReviewCount: () => `${API.browserBase}/work/items?scope=mine&include_done=false&limit=1`,
	},
	scenarios: {
		getInputs: () => `${API.browserBase}/fpa-cockpit/scenario`,
	},
	chatBrowser: {
		getSuggestions: () => `${API.browserBase}/chat-suggestions`,
		judgeAnswer: (messageId: string | number) =>
			`${API.browserBase}/chat/sidekick/messages/${encodeURIComponent(messageId)}/judge`,
		listAgents: () => `${API.browserBase}/chat/sidekick/agents`,
		getProactivePrompts: () => `${API.browserBase}/chat/sidekick/proactive`,
		listModels: () => `${API.browserBase}/ecl-dashboard/chat-models`,
	},
	answerReview: {
		getRatings: (ids: string | number) =>
			`${API.browserBase}/tests/answers/ratings?ids=${encodeURIComponent(ids)}`,
		saveRating: (messageId: string | number) =>
			`${API.browserBase}/tests/answers/${encodeURIComponent(messageId)}/rating`,
		getRubric: () => `${API.browserBase}/tests/rubric`,
		listSkillEvaluations: () => `${API.browserBase}/tests/skill-evals`,
		runSkillEvaluation: () => `${API.browserBase}/tests/skill-evals/run`,
		listCriteria: () => `${API.browserBase}/tests/rubric/criteria`,
	},
} as const;
