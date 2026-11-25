// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const creditRiskBrowserService = {
	listReportAgents: () =>
		sendHttpRequest(legacyEndpoints.creditRisk.listReportAgents(), { cache: 'no-store' }),
	listPrompts: () =>
		sendHttpRequest(legacyEndpoints.creditRisk.listPrompts(), { cache: 'no-store' }),
	exportReport: (query: string | URLSearchParams) =>
		sendHttpRequest(legacyEndpoints.creditRisk.exportReport(query), { cache: 'no-store' }),
	downloadDeck: (id: string | number) =>
		sendHttpRequest(legacyEndpoints.creditRisk.downloadDeck(id), { cache: 'no-store' }),
	getDeck: (id: string | number) =>
		sendHttpRequest(legacyEndpoints.creditRisk.getDeck(id), { cache: 'no-store' }),
	startDeck: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.creditRisk.startDeck(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	listDatasets: (query: string | URLSearchParams) =>
		sendHttpRequest(legacyEndpoints.creditRisk.listDatasets(query)),
};
