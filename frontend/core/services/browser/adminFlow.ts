// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';
import { failText } from '@lib/failText';

const API = '/api/admin/data-ops/flow';

export class ApiError extends Error {
	constructor(
		public status: number,
		message: string,
		public detail?: unknown,
	) {
		super(message);
	}
}

export async function requestAdminFlow<T>(path: string, init?: RequestInit): Promise<T> {
	const r = await sendHttpRequest(`${API}${path}`, { cache: 'no-store', ...init });
	if (!r.ok) {
		const d = await r.json().catch(() => ({}));
		const detail = (d as { detail?: unknown }).detail;
		const msg =
			typeof detail === 'string'
				? detail
				: typeof (detail as { message?: string })?.message === 'string'
					? (detail as { message: string }).message
					: failText(r.status);
		throw new ApiError(r.status, msg, detail);
	}
	return r.json() as Promise<T>;
}
