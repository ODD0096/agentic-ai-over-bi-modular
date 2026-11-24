// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// The organisation-scoped people routes of the Python API (tenancy.py, "an organisation's own people"), called with
// the caller's signed identity. The API decides whether the caller administers an organisation and which one; this
// file never takes an organisation from the browser.
import { fetchBackend } from '@/lib/backendFetch';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export type BackendAnswer<T> = { ok: true; data: T } | { ok: false; status: number; error: string };

export async function organisationCall<T>(
	userId: string,
	path: string,
	init: { method?: string; body?: unknown } = {},
): Promise<BackendAnswer<T>> {
	const res = await fetchBackend(`${PYTHON_API_URL}/api/tenancy/organisation${path}`, {
		method: init.method ?? 'GET',
		headers: {
			Accept: 'application/json',
			...(init.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
			...buildInternalIdentityHeaders(userId),
		},
		body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
		cache: 'no-store',
	});
	if (!res) {
		return {
			ok: false,
			status: 503,
			error: 'The service is restarting or unreachable. Try again in a moment.',
		};
	}
	const payload = (await res.json().catch(() => ({}))) as { detail?: unknown };
	if (!res.ok) {
		const detail = typeof payload.detail === 'string' ? payload.detail : 'Request failed.';
		return { ok: false, status: res.status, error: detail };
	}
	return { ok: true, data: payload as T };
}
