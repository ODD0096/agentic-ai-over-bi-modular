// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';
import { failText } from '@lib/failText';

export async function requestDashboardPin<T>(url: string, init?: RequestInit): Promise<T> {
	const res = await sendHttpRequest(url, {
		cache: 'no-store',
		...init,
		headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
	});
	if (!res.ok) {
		let msg = failText(res.status);
		try {
			const b = await res.json();
			msg = typeof b.detail === 'string' ? b.detail : (b.error ?? msg);
		} catch {
			/* keep */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}
