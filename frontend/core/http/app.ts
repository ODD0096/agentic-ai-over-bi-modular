// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { apiBaseUrl } from '@config/api';
import { createHttpClient } from './client';
import { requestIdInterceptor } from './interceptors/requestId';
import { unauthorizedInterceptor } from './interceptors/unauthorized';

/**
 * The client the services use by default. It works from both sides of a render, which is what lets the root layout prefetch
 * exactly what the browser then subscribes to: in the browser it reaches the permission-gated route handlers under `/api`,
 * on a server it reaches the Python API directly. A lost session sends the person to sign in (browser only).
 */
export const appHttp = createHttpClient({
	baseUrl: apiBaseUrl(),
	credentials: 'same-origin',
	interceptors: [requestIdInterceptor, unauthorizedInterceptor],
});
