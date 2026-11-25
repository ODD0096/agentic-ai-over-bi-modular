// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const chatToolsBrowserService = {
	list: (language: string | number) =>
		sendHttpRequest(legacyEndpoints.chatTools.list(language), { cache: 'no-store' }),
	save: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.chatTools.save(), {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
};
