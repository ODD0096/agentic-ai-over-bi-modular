// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const signInBrowserService = {
	getSession: () => sendHttpRequest(legacyEndpoints.signIn.getSession(), { cache: 'no-store' }),
	getDemoAccounts: () =>
		sendHttpRequest(legacyEndpoints.signIn.getDemoAccounts(), { cache: 'no-store' }),
	signInToDemo: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.signIn.getDemoAccounts(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
};
