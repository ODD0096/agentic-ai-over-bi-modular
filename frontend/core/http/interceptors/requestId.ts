// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { Interceptor } from '@core/http/types';

/** Tags every request with an id the server can log, so a failure on screen can be matched to a line in a log. */
export const requestIdInterceptor: Interceptor = {
	request: (request) => {
		if (!request.headers.has('x-request-id')) {
			request.headers.set('x-request-id', globalThis.crypto.randomUUID());
		}
		return request;
	},
};
