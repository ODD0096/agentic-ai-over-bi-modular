// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { CustomAnalysis } from '@/types/analysis';
import { pageQuery } from '@core/services/pagination';
import type { ItemResponse, PageParams, PagedResponse } from '@core/services/types';

export type CustomAnalysesListParams = PageParams & {
	/** Case-insensitive substring filter on the analysis name. */
	query?: string;
};

export type CustomAnalysisCreatePayload = {
	name: string;
	description: string;
	sql: string;
};

export const createCustomAnalysisService = (http: HttpClient) => ({
	/** One page of the list: `count` is this page, `total` every match. */
	list: (params?: CustomAnalysesListParams) =>
		http.get<PagedResponse<CustomAnalysis[]>>(endpoints.customAnalyses.list(), {
			query: {
				...(params?.query ? { query: params.query } : {}),
				...pageQuery(params),
			},
		}),

	validate: (sql: string) =>
		http.post<ItemResponse<{ valid: boolean; sql: string }>>(
			endpoints.customAnalyses.validate(),
			{
				sql,
			},
		),

	create: (payload: CustomAnalysisCreatePayload) =>
		http.post<ItemResponse<CustomAnalysis>>(endpoints.customAnalyses.list(), payload),

	update: (id: string, payload: CustomAnalysisCreatePayload) =>
		http.put<ItemResponse<CustomAnalysis>>(endpoints.customAnalyses.byId(id), payload),

	delete: (id: string) =>
		http.delete<ItemResponse<{ id: string }>>(endpoints.customAnalyses.byId(id)),
});

export type CustomAnalysisService = ReturnType<typeof createCustomAnalysisService>;

export const customAnalysisService = createCustomAnalysisService(appHttp);
