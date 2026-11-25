// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { failText } from '@lib/failText';
import { sendHttpRequest } from '@core/http/client';

/* Calls to the Budgeting & FP&A API (/api/fpa/…), relayed with the caller's identity. A refusal keeps the API's
   code (ACCESS_DENIED, MISSING_INPUT, STALE_VERSION, HARD_CONTROL_FAILED …) so a screen can say what to do. */

export class FpaError extends Error {
	status: number;
	code?: string;
	needsSetup?: boolean;
	detail?: Record<string, unknown>;
	constructor(status: number, detail: unknown) {
		const d = (detail ?? {}) as { message?: string; code?: string; needs_setup?: boolean };
		super(typeof detail === 'string' ? detail : (d.message ?? failText(status)));
		this.status = status;
		if (typeof detail !== 'string') {
			this.code = d.code;
			this.needsSetup = d.needs_setup;
			this.detail = detail as Record<string, unknown>;
		}
	}
}

export async function fpa<T>(path: string, init?: RequestInit): Promise<T> {
	const res = await sendHttpRequest(`/api${path}`, {
		...init,
		headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
		cache: 'no-store',
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown };
		throw new FpaError(res.status, d.detail);
	}
	return res.json() as Promise<T>;
}

export const post = <T>(path: string, body: unknown) =>
	fpa<T>(path, { method: 'POST', body: JSON.stringify(body) });
export const put = <T>(path: string, body: unknown) =>
	fpa<T>(path, { method: 'PUT', body: JSON.stringify(body) });

/** A fresh idempotency key for one user action (a retry of the same action reuses it). */
export const actionKey = (prefix: string) =>
	`${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
