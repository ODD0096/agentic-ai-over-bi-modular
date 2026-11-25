// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';
import { failText } from '@lib/failText';

export async function requestAnswerTest<T>(
	url: string,
	method = 'GET',
	body?: unknown,
): Promise<T> {
	const res = await sendHttpRequest(url, {
		method,
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
		cache: 'no-store',
	});
	if (!res.ok) {
		let msg = failText(res.status);
		try {
			const b = await res.json();
			msg = b.detail ?? b.error ?? msg;
		} catch {
			/* keep */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}

export async function saveUserCriterion<T>(
	url: string,
	method: string,
	body?: unknown,
): Promise<T> {
	const res = await sendHttpRequest(url, {
		method,
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: string };
		throw new Error(failText(res.status, d.detail));
	}
	return res.json() as Promise<T>;
}
