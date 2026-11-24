// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import 'server-only';
import { pythonApiUrl } from '@/config/env';
import { createHttpClient } from './client';
import { identityInterceptor } from './interceptors/identity';
import { requestIdInterceptor } from './interceptors/requestId';
import { BACKEND_RETRY } from './retry';

/**
 * The client for server components and route handlers: straight to the Python API, signed as `userId`, reads retried
 * while the API restarts. Created per request because the identity (and its timestamp) belongs to one caller.
 */
export const createServerHttp = (identity: { userId: string; admin?: boolean }) =>
	createHttpClient({
		baseUrl: `${pythonApiUrl()}/api`,
		retry: BACKEND_RETRY,
		interceptors: [
			requestIdInterceptor,
			identityInterceptor(identity.userId, { admin: identity.admin }),
		],
	});
