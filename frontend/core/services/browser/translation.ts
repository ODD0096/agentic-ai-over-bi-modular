// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const translationBrowserService = {
	translate: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.translation.translate(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	adaptDialect: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.translation.adaptDialect(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	toEnglish: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.translation.toEnglish(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	getDictionary: () =>
		sendHttpRequest(legacyEndpoints.translation.getDictionary(), { cache: 'no-store' }),
};
