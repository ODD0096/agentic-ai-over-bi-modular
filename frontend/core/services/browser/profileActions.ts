// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';

export async function updatePersonalSettings(path: string, method: string, body?: unknown) {
	const res = await sendHttpRequest(`/api/me/${path}`, {
		method,
		headers: { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
	});
	if (!res.ok) {
		const d = (await res.json().catch(() => ({}))) as { detail?: unknown };
		throw new Error(
			typeof d.detail === 'string' ? d.detail : `The change was not saved (${res.status})`,
		);
	}
	return res.json();
}
