// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { NextResponse } from 'next/server';
import { getPrisma } from '@/lib/prisma';
import { withPermission } from '@/auth/with-auth';
import { callerTenantId, noOrganisation } from '@/auth/tenant-scope';
import { acronymSelect } from '@/lib/apiSelects';

type Ctx = { params: Promise<{ id: string }> };

const notFound = () => NextResponse.json({ error: 'Acronym not found' }, { status: 404 });

// An acronym of another organisation is not found (roadmap spec 0.3).
export const PATCH = withPermission<Ctx>({ acronym: ['update'] })(async (req, { params, user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const { id } = await params;
	const body = await req.json();

	const data: Record<string, string> = {};
	if (typeof body.name === 'string') data.name = body.name;
	if (typeof body.description === 'string') data.description = body.description;

	const { count } = await prisma.acronym.updateMany({ where: { id, tenantId }, data });
	if (!count) return notFound();
	const acronym = await prisma.acronym.findFirst({ where: { id, tenantId }, select: acronymSelect });
	return NextResponse.json(acronym);
});

export const DELETE = withPermission<Ctx>({ acronym: ['delete'] })(async (_req, { params, user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const { id } = await params;
	const { count } = await prisma.acronym.deleteMany({ where: { id, tenantId } });
	if (!count) return notFound();
	return new Response(null, { status: 204 });
});
