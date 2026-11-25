// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';
import { failText } from '@lib/failText';

async function readError(res: Response): Promise<string> {
	let msg = failText(res.status);
	try {
		const body = await res.json();
		msg = typeof body.detail === 'string' ? body.detail : (body.error ?? msg);
	} catch {
		/* keep */
	}
	return msg;
}

export async function getJson<T>(url: string): Promise<T> {
	const res = await sendHttpRequest(url, { cache: 'no-store' });
	if (!res.ok) throw new Error(await readError(res));
	return res.json() as Promise<T>;
}

export async function sendJson<T>(
	url: string,
	method: 'POST' | 'PATCH' | 'PUT' | 'DELETE',
	body?: unknown,
): Promise<T> {
	const res = await sendHttpRequest(url, {
		method,
		cache: 'no-store',
		headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
	});
	if (!res.ok) throw new Error(await readError(res));
	return res.json() as Promise<T>;
}
