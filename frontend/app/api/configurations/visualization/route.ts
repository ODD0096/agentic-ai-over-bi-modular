// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { NextResponse } from 'next/server';
import { getPrisma } from '@/lib/prisma';
import { VISUALIZATION_ENABLED_KEY, isVisualizationEnabled } from '@/lib/configurations';
import { withPermission } from '@/auth/with-auth';
import { isPlatformAdmin } from '@/auth/platform-admin';
import { platformAdminsOnly } from '@/auth/tenant-scope';

// Report whether the instance-wide "Visualize SQL Results" setting is on.
//
// The flag lives under Settings > Agent Settings, stored in the
// `configurations` key/value table. The chat proxy route resolves the value per
// request, so a client cannot override it.
export const GET = withPermission({ visualization: ['read'] })(async () => {
	return NextResponse.json({ enabled: await isVisualizationEnabled() });
});

// Turn the instance-wide "Visualize SQL Results" setting on or off (admin-only).
//
// Chat resolves the value per request, so the change takes effect on the next
// question without a client reload. It gates chart *generation* only — the
// result table still renders when it is off.
// A platform-wide switch (one row per key, read for every organisation, also by the ingestion service):
// platform administrators only (roadmap spec 0.3).
export const PUT = withPermission({ visualization: ['manage'] })(async (req, { user }) => {
	if (!isPlatformAdmin(user)) return platformAdminsOnly();
	const prisma = getPrisma();
	const body = await req.json();
	const enabled = body.enabled === true;
	const value = enabled ? 'true' : 'false';

	await prisma.configuration.upsert({
		where: { key: VISUALIZATION_ENABLED_KEY },
		create: { key: VISUALIZATION_ENABLED_KEY, value },
		update: { value },
	});

	return NextResponse.json({ enabled });
});
