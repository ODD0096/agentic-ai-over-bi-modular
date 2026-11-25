// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';
import { failText } from '@lib/failText';

export async function requestAdminMetrics<T>(
	url: string,
	method: 'GET' | 'POST' | 'PUT' = 'GET',
	body?: unknown,
): Promise<T> {
	const r = await sendHttpRequest(url, {
		method,
		cache: 'no-store',
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!r.ok) {
		const d = await r.json().catch(() => ({}));
		throw new Error(failText(r.status, d.detail));
	}
	return r.json();
}

export async function requestAgentGovernance<T>(
	url: string,
	method: 'GET' | 'POST' = 'GET',
	body?: unknown,
): Promise<T> {
	const r = await sendHttpRequest(url, {
		method,
		cache: 'no-store',
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!r.ok) {
		const d = await r.json().catch(() => ({}));
		const det = d.detail;
		throw new Error(
			typeof det === 'string'
				? det
				: det?.message
					? `${det.message}${det.violations ? ' ' + det.violations.map((v: { reason: string }) => v.reason).join('; ') : ''}`
					: `Not done (${r.status})`,
		);
	}
	return r.json();
}

export async function readAgentStudio<T>(url: string): Promise<T> {
	const r = await sendHttpRequest(url, { cache: 'no-store' });
	if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? 'Not available');
	return r.json();
}

export async function saveAiGovernance(url: string, body: unknown): Promise<void> {
	const r = await sendHttpRequest(url, {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
	});
	if (!r.ok)
		throw new Error((await r.json().catch(() => ({}))).detail ?? `Not saved (${r.status})`);
}
