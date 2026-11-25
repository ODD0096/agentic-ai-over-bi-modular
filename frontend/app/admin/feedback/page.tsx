// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { dehydrate, HydrationBoundary, QueryClient } from '@tanstack/react-query';
import { redirect } from 'next/navigation';
import { requireAdmin } from '@/auth/auth-guards';
import { userCan } from '@/auth/permissions';
import { Resource, Action } from '@core/migration/access';
import { createServerHttp } from '@core/http/server';
import { createAdminFeedbackService } from '@core/services/adminFeedback/adminFeedback.service';
import { AdminFeedback } from '@features/admin-feedback/components/AdminFeedback';
import { feedbackQuery } from '@features/admin-feedback/hooks/useAdminFeedback';

const Page = async () => {
	const { user } = await requireAdmin();
	if (!userCan({ id: user.id, role: user.role ?? null }, { [Resource.Catalog]: [Action.Read] }))
		redirect('/admin');
	const service = createAdminFeedbackService(createServerHttp({ userId: user.id }));
	const client = new QueryClient();
	await client.prefetchQuery({
		...feedbackQuery(user.id, ''),
		queryFn: ({ signal }) => service.list('', signal),
	});
	return (
		<HydrationBoundary state={dehydrate(client)}>
			<AdminFeedback userId={user.id} />
		</HydrationBoundary>
	);
};

export default Page;
