// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { API } from '@/config/api';
import { createHttpClient } from './client';
import { requestIdInterceptor } from './interceptors/requestId';
import { unauthorizedInterceptor } from './interceptors/unauthorized';

/** The client for code running in the browser: the Next route handlers (the BFF) on the same origin, cookies sent, a lost session sends the person to sign in. */
export const browserHttp = createHttpClient({
	baseUrl: API.browserBase,
	credentials: 'same-origin',
	interceptors: [requestIdInterceptor, unauthorizedInterceptor],
});
