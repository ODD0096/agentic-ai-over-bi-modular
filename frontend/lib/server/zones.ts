// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import 'server-only';

import { userCan } from '@/auth/permissions';
import type { ResolvedUser } from '@/auth/resolve-user';
import { fetchBackend } from '@/lib/backendFetch';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';
import type { Zone } from '@/types/zones';

export async function readZones(user: ResolvedUser): Promise<Zone[]> {
	if (!userCan(user, { zone: ['read'] })) throw new Error('Zone read permission required.');
	const base = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';
	const response = await fetchBackend(base + '/api/zones', {
		headers: buildInternalIdentityHeaders(user.id),
		cache: 'no-store',
	});
	if (!response?.ok) throw new Error('Failed to load zones.');
	const { data }: { data: Zone[] } = await response.json();
	return data;
}
