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
} as const;
