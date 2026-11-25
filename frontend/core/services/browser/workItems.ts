// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const workItemsBrowserService = {
	submitDecision: (itemId: string | number, body: unknown) =>
		sendHttpRequest(legacyEndpoints.workItems.submitDecision(itemId), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	getReviewCount: () =>
		sendHttpRequest(legacyEndpoints.workItems.getReviewCount(), { cache: 'no-store' }),
};
