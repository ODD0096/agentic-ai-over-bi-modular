// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import { TextMatchOption } from '@/enums/search';
import type { GlobalSearchItem, GlobalSearchRequest } from '@/types/search';
import type { ItemResponse, ListResponse } from '@core/services/types';

const withDefaults = (payload: GlobalSearchRequest): GlobalSearchRequest => ({
	text_match_option: TextMatchOption.Contains,
	...payload,
	// Both text flags spelled out rather than left to the backend, whose own defaults differ from each other, so what a caller
	// omitting `filters` gets is readable here instead of only in the Python request model.
	filters: { description: true, synonyms: true, ...payload.filters },
});

/**
 * Both calls throw an `ApiError` on failure, so a failed search is told apart from one that matched nothing. A caller that
 * cancels a search passes the `signal` of its `AbortController`; a cancelled call throws an error with code `aborted`, which
 * the caller ignores.
 */
export const createSearchService = (http: HttpClient) => ({
	globalSearch: (payload: GlobalSearchRequest, signal?: AbortSignal) =>
		http.post<ListResponse<GlobalSearchItem[]>>(
			endpoints.search.global(),
			withDefaults(payload),
			{
				signal,
			},
		),

	globalSearchCount: (payload: GlobalSearchRequest, signal?: AbortSignal) =>
		http.post<ItemResponse<Record<string, number>>>(
			endpoints.search.globalCount(),
			withDefaults(payload),
			{ signal },
		),
});

export type SearchService = ReturnType<typeof createSearchService>;

export const searchService = createSearchService(appHttp);
