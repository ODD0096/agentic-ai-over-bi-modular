// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const scenariosBrowserService = {
	getInputs: () => sendHttpRequest(legacyEndpoints.scenarios.getInputs(), { cache: 'no-store' }),
	run: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.scenarios.getInputs(), {
			method: 'POST',
			cache: 'no-store',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
};
