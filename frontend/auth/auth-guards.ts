// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { isPlatformAdmin } from '@/auth/platform-admin';
import { headers } from 'next/headers';
import { redirect } from 'next/navigation';
import { auth } from '@/auth/auth';
import { Role } from '@core/migration/access';

/** Authoritative session lookup for server components and route handlers. */
export const getCurrentSession = async () => auth.api.getSession({ headers: await headers() });

/** Require any authenticated user; redirect to /login otherwise. */
export const requireUser = async () => {
	const session = await getCurrentSession();
	if (!session) redirect('/login');
	return session;
};

/**
 * Require an admin. This is the real authorization gate — proxy.ts only does an
 * optimistic cookie-presence check and cannot read the role.
 */
export const requireAdmin = async () => {
	const session = await requireUser();
	if (session.user.role !== Role.Admin) redirect('/chat');
	return session;
};

/** Accounts of every organisation: platform administrators only (roadmap spec 0.3). An organisation's
    administrator goes to their own organisation's people instead. */
export const requirePlatformAdmin = async () => {
	const session = await requireAdmin();
	if (!isPlatformAdmin(session.user)) redirect('/admin/people');
	return session;
};
