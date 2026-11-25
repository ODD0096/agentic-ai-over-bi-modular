// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { requireAdmin } from '@/auth/auth-guards';
import { getPrisma } from '@/lib/prisma';
import { SsoConfigForm, type SsoStatus } from '@/features/settings/components/SsoConfigForm';

const AdminSsoPage = async () => {
	await requireAdmin();
	const prisma = getPrisma();
	// Fetch on the server so the form renders with the correct state on first
	// paint (no flash of the empty registration form before the client fetch).
	const rows = await prisma.ssoProvider.findMany({
		select: { providerId: true, issuer: true, domain: true },
	});
	// Mapped to the `SsoProvider` shape `GET /api/sso-providers` returns, so the
	// form reads the same field names whether it renders from this server fetch
	// or from a later client refresh.
	const providers = rows.map(
		({
			providerId,
			issuer,
			domain,
		}: {
			providerId: string;
			issuer: string;
			domain: string;
		}) => ({
			provider_id: providerId,
			issuer,
			domain,
		}),
	);
	// what the status panel states, from the stored rows only (screen audit 20 Nov 2026: no status was shown)
	const ssoAccounts = rows.length
		? await prisma.account.findMany({
				where: {
					providerId: { in: rows.map((r: { providerId: string }) => r.providerId) },
				},
				select: { createdAt: true },
				orderBy: { createdAt: 'desc' },
			})
		: [];
	const status: SsoStatus = {
		accounts: ssoAccounts.length,
		lastLinked: ssoAccounts[0]?.createdAt.toISOString() ?? null,
		callbackUrl: `${(process.env.APP_URL ?? '').replace(/\/+$/, '') || '<APP_URL>'}/api/auth/sso/callback/sso`,
	};
	return <SsoConfigForm initialProviders={providers} status={status} />;
};

export default AdminSsoPage;
