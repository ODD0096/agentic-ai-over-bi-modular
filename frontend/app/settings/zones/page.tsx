// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { dehydrate, HydrationBoundary, QueryClient } from '@tanstack/react-query';
import { requireAdmin } from '@/auth/auth-guards';
import { ZonesSettings } from '@/features/settings/components/ZonesSettings';
import { zoneQueries } from '@core/services/zones';
import { readZones } from '@/lib/server/zones';

const Page = async () => {
	const { user } = await requireAdmin();
	const client = new QueryClient();
	await client.prefetchQuery({
		...zoneQueries.list(user.id),
		queryFn: () => readZones({ id: user.id, role: user.role ?? null }),
	});
	return (
		<HydrationBoundary state={dehydrate(client)}>
			<ZonesSettings currentUserId={user.id} />
		</HydrationBoundary>
	);
};

export default Page;
