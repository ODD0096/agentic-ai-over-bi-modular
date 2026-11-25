// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it, vi } from 'vitest';
import { LegacyOrRedirect } from './LegacyOrRedirect';
import { getTenant } from '@/lib/tenant/server';

vi.mock('@/auth/auth-guards', () => ({ requireUser: async () => ({ user: { id: 'user' } }) }));
vi.mock('@/lib/tenant/server', () => ({ getTenant: vi.fn() }));
vi.mock('next/navigation', () => ({
	redirect: (url: string) => {
		throw new Error(url);
	},
}));

describe('legacy dashboard deep links', () => {
	it('redirects a missing tenant and preserves repeated filters and encoded values', async () => {
		vi.mocked(getTenant).mockResolvedValue(null);
		await expect(
			LegacyOrRedirect({
				to: '/dashboards/fpa-performance',
				children: 'legacy',
				searchParams: Promise.resolve({ period: 'Q1', region: ['A&B', 'East'] }),
			}),
		).rejects.toThrow('/dashboards/fpa-performance?period=Q1&region=A%26B&region=East');
	});
});
