// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { ConversationAnalytics } from '@/types/analytics';
import type { PageParams } from '@core/services/types';

export type AnalyticsPage = { data: ConversationAnalytics[]; total: number };

/** Analytics rows are written server-side in the chat proxy route; the client only reads the report. */
export const createAnalyticsService = (http: HttpClient) => ({
	list: (params: PageParams = {}) =>
		http.get<AnalyticsPage>(endpoints.analytics.list(), { query: { ...params } }),
});

export type AnalyticsService = ReturnType<typeof createAnalyticsService>;

export const analyticsService = createAnalyticsService(appHttp);
