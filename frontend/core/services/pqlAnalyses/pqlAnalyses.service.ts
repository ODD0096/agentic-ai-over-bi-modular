// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { PqlAnalysis } from '@/types/analysis';
import { pageQuery } from '@core/services/pagination';
import type { ItemResponse, PageParams, PagedResponse } from '@core/services/types';

export type PqlAnalysesListParams = PageParams & {
	/** Case-insensitive substring filter on the analysis name. */
	query?: string;
};

export type PqlAnalysisCreatePayload = {
	name: string;
	description: string;
	pql: string;
};

export const createPqlAnalysisService = (http: HttpClient) => ({
	/** One page of the list: `count` is this page, `total` every match. */
	list: (params?: PqlAnalysesListParams) =>
		http.get<PagedResponse<PqlAnalysis[]>>(endpoints.pqlAnalyses.list(), {
			query: {
				...(params?.query ? { query: params.query } : {}),
				...pageQuery(params),
			},
		}),

	create: (payload: PqlAnalysisCreatePayload) =>
		http.post<ItemResponse<PqlAnalysis>>(endpoints.pqlAnalyses.list(), payload),

	update: (id: string, payload: PqlAnalysisCreatePayload) =>
		http.put<ItemResponse<PqlAnalysis>>(endpoints.pqlAnalyses.byId(id), payload),

	delete: (id: string) =>
		http.delete<ItemResponse<{ id: string }>>(endpoints.pqlAnalyses.byId(id)),
});

export type PqlAnalysisService = ReturnType<typeof createPqlAnalysisService>;

export const pqlAnalysisService = createPqlAnalysisService(appHttp);
