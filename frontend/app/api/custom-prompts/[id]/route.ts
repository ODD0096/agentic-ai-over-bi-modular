// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { NextResponse } from 'next/server';
import { getPrisma } from '@/lib/prisma';
import { withPermission } from '@/auth/with-auth';
import { callerTenantId, noOrganisation } from '@/auth/tenant-scope';

type Ctx = { params: Promise<{ id: string }> };

const promptSelect = { id: true, content: true } as const;
const notFound = () => NextResponse.json({ error: 'Custom prompt not found' }, { status: 404 });

// A prompt of another organisation is not found (roadmap spec 0.3).
export const GET = withPermission<Ctx>({ prompt: ['read'] })(async (_req, { params, user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const { id } = await params;
	const prompt = await prisma.prompt.findFirst({ where: { id, tenantId }, select: promptSelect });
	if (!prompt) return notFound();
	return NextResponse.json(prompt);
});

export const PATCH = withPermission<Ctx>({ prompt: ['update'] })(async (req, { params, user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const { id } = await params;
	const body = await req.json();

	const data: Record<string, string> = {};
	if (typeof body.content === 'string') data.content = body.content;

	const { count } = await prisma.prompt.updateMany({ where: { id, tenantId }, data });
	if (!count) return notFound();
	return NextResponse.json(await prisma.prompt.findFirst({ where: { id, tenantId }, select: promptSelect }));
});

export const DELETE = withPermission<Ctx>({ prompt: ['delete'] })(async (_req, { params, user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const { id } = await params;
	const { count } = await prisma.prompt.deleteMany({ where: { id, tenantId } });
	if (!count) return notFound();
	return new Response(null, { status: 204 });
});
