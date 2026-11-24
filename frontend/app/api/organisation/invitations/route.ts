// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// An organisation administrator's invitations (screen audit 20 Nov 2026, Accounts and invitations): the same invite
// link as the platform flow (lib/invitations), bound to the caller's organisation by the API first. The API checks
// that the caller administers an organisation; on any refusal no link is made.
import { NextResponse } from 'next/server';
import { withPermission } from '@/auth/with-auth';
import {
	createInvitation,
	deleteInvitationsFor,
	InviteConflictError,
	listInvitations,
	parseInviteRole,
} from '@/lib/invitations';
import { organisationCall } from '@/lib/server/organisationBackend';

export const dynamic = 'force-dynamic';

const publicAppUrl = (request: Request): string =>
	process.env.APP_URL?.replace(/\/+$/, '') || new URL(request.url).origin;

type Pending = { tenant_id: string; invitations: { email: string; role: string }[] };

export const GET = withPermission({ user: ['list'] })(async (request, { user }) => {
	const pending = await organisationCall<Pending>(user.id, '/invitations');
	if (!pending.ok) return NextResponse.json({ error: pending.error }, { status: pending.status });
	const mine = new Set(pending.data.invitations.map((i) => i.email.toLowerCase()));
	const links = (await listInvitations(publicAppUrl(request))).filter(
		(i) => i.kind === 'invite' && mine.has(i.email.toLowerCase()),
	);
	return NextResponse.json({ invitations: links });
});

export const POST = withPermission({ user: ['create'] })(async (request, { user }) => {
	let body: { email?: unknown; name?: unknown; role?: unknown };
	try {
		body = (await request.json()) as typeof body;
	} catch {
		return NextResponse.json({ error: 'A JSON body is required.' }, { status: 400 });
	}
	const email = typeof body.email === 'string' ? body.email.trim().toLowerCase() : '';
	const name = typeof body.name === 'string' ? body.name.trim() : '';
	const role = parseInviteRole(body.role ?? 'viewer');
	if (!email || !role) {
		return NextResponse.json({ error: 'An email and a role are required.' }, { status: 400 });
	}
	// the API binds the address to the caller's organisation, or refuses (not an organisation administrator, …)
	const bound = await organisationCall(user.id, '/invitations', {
		method: 'POST',
		body: { email, role },
	});
	if (!bound.ok) return NextResponse.json({ error: bound.error }, { status: bound.status });
	try {
		const invitation = await createInvitation({
			email,
			name,
			role,
			createdById: user.id,
			appUrl: publicAppUrl(request),
		});
		return NextResponse.json(
			{
				url: invitation.url,
				email: invitation.email,
				expires_at: invitation.expires_at.toISOString(),
			},
			{ status: 201 },
		);
	} catch (error) {
		// no link: take the binding back so nothing is left pending
		await organisationCall(user.id, `/invitations/${encodeURIComponent(email)}`, {
			method: 'DELETE',
		});
		if (error instanceof InviteConflictError) {
			return NextResponse.json({ error: error.message }, { status: 409 });
		}
		throw error;
	}
});

// ?email=… withdraws the caller's organisation's invitation for that address (link and binding)
export const DELETE = withPermission({ user: ['delete'] })(async (request, { user }) => {
	const email = (new URL(request.url).searchParams.get('email') ?? '').trim().toLowerCase();
	if (!email) return NextResponse.json({ error: 'An email is required.' }, { status: 400 });
	const gone = await organisationCall(user.id, `/invitations/${encodeURIComponent(email)}`, {
		method: 'DELETE',
	});
	if (!gone.ok) return NextResponse.json({ error: gone.error }, { status: gone.status });
	await deleteInvitationsFor(email);
	return NextResponse.json({ email, withdrawn: true });
});
