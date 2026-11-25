// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';
import { failText } from '@lib/failText';

export async function requestAutomation<T = unknown>(
	path: string,
	method = 'GET',
	body?: unknown,
): Promise<T> {
	const res = await sendHttpRequest(`/api/automations/${path}`, {
		method,
		headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
		cache: 'no-store',
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown };
		const detail = Array.isArray(d.detail)
			? d.detail.map((x: { msg?: string }) => x.msg ?? '').join('; ')
			: typeof d.detail === 'string'
				? d.detail
				: '';
		throw new Error(detail || failText(res.status));
	}
	return res.json() as Promise<T>;
}
