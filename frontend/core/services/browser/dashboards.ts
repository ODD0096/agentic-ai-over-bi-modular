// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const dashboardsBrowserService = {
	listSuggestions: () =>
		sendHttpRequest(legacyEndpoints.dashboards.listSuggestions(), { cache: 'no-store' }),
	refreshSuggestions: () =>
		sendHttpRequest(legacyEndpoints.dashboards.refreshSuggestions(), { method: 'POST' }),
	list: () => sendHttpRequest(legacyEndpoints.dashboards.list(), { cache: 'no-store' }),
};
