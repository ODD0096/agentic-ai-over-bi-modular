// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// The organisation's acronyms (the SQL agent's glossary): read and written for the caller's organisation only
// (roadmap spec 0.3).
import { NextResponse } from 'next/server';
import { getPrisma } from '@/lib/prisma';
import { withPermission } from '@/auth/with-auth';
import { callerTenantId, noOrganisation } from '@/auth/tenant-scope';
import { acronymSelect } from '@/lib/apiSelects';

export const GET = withPermission({ acronym: ['read'] })(async (req, { user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const { searchParams } = new URL(req.url);
	const name = searchParams.get('name')?.trim();

	if (name) {
		const existing = await prisma.acronym.findFirst({ where: { tenantId, name }, select: { id: true } });
		return NextResponse.json({ exists: existing !== null });
	}

	const acronyms = await prisma.acronym.findMany({
		where: { tenantId },
		orderBy: { created_at: 'desc' },
		select: acronymSelect,
	});
	return NextResponse.json(acronyms);
});

export const POST = withPermission({ acronym: ['create'] })(async (req, { user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const body = await req.json();
	const acronym = await prisma.acronym.create({
		data: {
			tenantId,
			name: body.name,
			description: body.description ?? '',
		},
		select: acronymSelect,
	});
	return NextResponse.json(acronym, { status: 201 });
});
