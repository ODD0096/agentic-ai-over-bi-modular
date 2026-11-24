// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// An organisation administrator removes a person of their own organisation, with a reason. The API checks the
// caller and that the person is in the caller's organisation, takes them out and records it; here their sessions
// end so they are signed out at once. The account itself stays (unassigned: no data).
import { NextResponse } from 'next/server';
import { withPermission } from '@/auth/with-auth';
import { getPrisma } from '@/lib/prisma';
import { organisationCall } from '@/lib/server/organisationBackend';

export const dynamic = 'force-dynamic';

type RouteContext = { params: Promise<{ userId: string }> };

export const DELETE = withPermission<RouteContext>({ user: ['delete'] })(async (
	request,
	{ user, params },
) => {
	const { userId } = await params;
	let reason = '';
	try {
		const body = (await request.json()) as { reason?: unknown };
		reason = typeof body.reason === 'string' ? body.reason : '';
	} catch {
		return NextResponse.json({ error: 'A reason is required.' }, { status: 400 });
	}
	const removed = await organisationCall(
		user.id,
		`/members/${encodeURIComponent(userId)}/remove`,
		{ method: 'POST', body: { reason } },
	);
	if (!removed.ok) {
		return NextResponse.json({ error: removed.error }, { status: removed.status });
	}
	await getPrisma().session.deleteMany({ where: { userId } });
	return NextResponse.json({ user_id: userId, removed: true });
});
