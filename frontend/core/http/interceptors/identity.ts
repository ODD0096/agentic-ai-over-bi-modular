// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import 'server-only';
import { buildInternalIdentityHeaders } from '@lib/internalIdentity';
import type { Interceptor } from '@core/http/types';

/**
 * Names the caller to the Python API on the private Next.js to FastAPI hop, signed so the backend can tell it came from
 * here. The headers are rebuilt for every request (the timestamp ages out) and replace any a caller tried to set, so an
 * identity cannot be smuggled in.
 */
export const identityInterceptor = (
	userId: string,
	options: { admin?: boolean } = {},
): Interceptor => ({
	request: (request) => {
		for (const [name, value] of Object.entries(buildInternalIdentityHeaders(userId, options))) {
			request.headers.set(name, value);
		}
		return request;
	},
});
