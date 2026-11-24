// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { QueryParams } from './types';

/**
 * Query string for a request. Missing values are left out, an array becomes one comma-separated value (as the previous
 * client sent it), numbers and booleans are written as text so callers do not stringify first.
 */
export const toQueryString = (query: QueryParams = {}): string => {
	const params = new URLSearchParams();
	for (const [key, value] of Object.entries(query)) {
		if (value === undefined || value === null) continue;
		params.append(key, Array.isArray(value) ? value.toString() : String(value));
	}
	return params.toString();
};

/** Join a base URL and a path (with or without a leading slash) and append the query. */
export const buildUrl = (baseUrl: string, path: string, query?: QueryParams): string => {
	const base = baseUrl.replace(/\/+$/, '');
	const joined = `${base}/${path.replace(/^\/+/, '')}`;
	const qs = toQueryString(query);
	return qs ? `${joined}${joined.includes('?') ? '&' : '?'}${qs}` : joined;
};
