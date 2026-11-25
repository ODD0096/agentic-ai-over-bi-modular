// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { redirect } from 'next/navigation';
import type { ReactNode } from 'react';
import { requireUser } from '@/auth/auth-guards';
import { getTenant } from '@/lib/tenant/server';
import { legacyFpaOn } from '@/lib/tenant/types';

export type LegacySearchParams = Promise<Record<string, string | string[] | undefined>>;

export async function LegacyOrRedirect({
	to,
	children,
	searchParams,
}: {
	to: string;
	children: ReactNode;
	searchParams: LegacySearchParams;
}) {
	const session = await requireUser();
	if (legacyFpaOn(await getTenant(session.user.id))) return children;
	const query = new URLSearchParams();
	for (const [name, value] of Object.entries(await searchParams)) {
		if (Array.isArray(value)) value.forEach((item) => query.append(name, item));
		else if (value !== undefined) query.append(name, value);
	}
	redirect(query.size ? to + '?' + query.toString() : to);
}
