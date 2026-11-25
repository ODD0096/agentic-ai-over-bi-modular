// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';

export async function requestPlanningControl<T>(url: string, body?: unknown): Promise<T> {
	const res = await sendHttpRequest(url, {
		method: body === undefined ? 'GET' : 'POST',
		cache: 'no-store',
		headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
	});
	const data = await res.json().catch(() => ({}));
	if (!res.ok) {
		const d = (data as { detail?: unknown }).detail;
		const msg =
			typeof d === 'string'
				? d
				: d && typeof d === 'object' && 'message' in d
					? String((d as { message: unknown }).message)
					: res.status === 404
						? 'Not available to you.'
						: 'This could not be done right now.';
		throw new Error(msg);
	}
	return data as T;
}
