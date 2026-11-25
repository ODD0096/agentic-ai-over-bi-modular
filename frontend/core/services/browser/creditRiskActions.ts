// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';
import { failText } from '@lib/failText';

export async function readCreditRisk<T>(url: string): Promise<T> {
	const res = await sendHttpRequest(url, { cache: 'no-store' });
	if (!res.ok) {
		let msg = failText(res.status);
		try {
			const body = await res.json();
			msg = body.detail ?? body.error ?? msg;
		} catch {
			/* keep default */
		}
		throw new Error(msg);
	}
	return res.json() as Promise<T>;
}

export async function requestDashboardVersion<T>(url: string, init?: RequestInit): Promise<T> {
	const res = await sendHttpRequest(url, init);
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: string };
		throw new Error(failText(res.status, d.detail));
	}
	return res.json() as Promise<T>;
}

export async function sendCustomDashboard<T>(url: string, method: string): Promise<T> {
	const res = await sendHttpRequest(url, { method });
	if (!res.ok) throw new Error(failText(res.status));
	return res.json() as Promise<T>;
}
