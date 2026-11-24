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
