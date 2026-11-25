// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import 'server-only';

// The signed-in person's organisation (tenant), read on the server from the API: the app name, wording and which
// dashboards it has. Never another organisation's. Null when the person has no organisation (they see no data).
import { buildInternalIdentityHeaders } from '@lib/internalIdentity';
import type { Tenant } from '@lib/tenant/types';
import { sendHttpRequest } from '@core/http/client';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export async function getTenant(userId: string): Promise<Tenant | null> {
	if (!userId) return null;
	try {
		const res = await sendHttpRequest(`${PYTHON_API_URL}/api/tenancy/me`, {
			headers: { Accept: 'application/json', ...buildInternalIdentityHeaders(userId) },
			cache: 'no-store',
		});
		return res.ok ? ((await res.json()) as Tenant) : null;
	} catch {
		return null;
	}
}

/** Where an organisation's dashboards live. */
// every organisation's dashboards live on the shared engine; the argument is kept for callers
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export const dashboardHome = (_t: Tenant | null): string => '/dashboards';
