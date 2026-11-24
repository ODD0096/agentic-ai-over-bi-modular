// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { redirect } from 'next/navigation';
import { Role } from '@core/migration/access';
import { getCurrentSession } from '@/auth/auth-guards';
import { dashboardHome, getTenant } from '@lib/tenant/server';

// Home is the organisation's own dashboards; an administrator starts in the admin console. With the Work platform
// switched on (FRONTIER_HOME_COCKPIT=1) everyone else starts in their Home cockpit; /home works either way.
export default async function Home() {
	const session = await getCurrentSession();
	if (session?.user.role === Role.Admin) redirect('/admin');
	if (process.env.FRONTIER_HOME_COCKPIT === '1') redirect('/home');
	redirect(dashboardHome(await getTenant(session?.user.id ?? '')));
}
