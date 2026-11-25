// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { sendHttpRequest } from '@core/http/client';

export const act = async (url: string, method: string, body?: unknown) => {
	const r = await sendHttpRequest(url, {
		method,
		headers: body ? { 'Content-Type': 'application/json' } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? 'That did not work.');
	return r.json();
};
