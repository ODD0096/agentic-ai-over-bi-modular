// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// The organisation's custom prompts (added to the SQL agent's instructions): read and written for the caller's
// organisation only (roadmap spec 0.3).
import { NextResponse } from 'next/server';
import { getPrisma } from '@/lib/prisma';
import { withPermission } from '@/auth/with-auth';
import { callerTenantId, noOrganisation } from '@/auth/tenant-scope';

const promptSelect = { id: true, content: true } as const;

export const GET = withPermission({ prompt: ['read'] })(async (_req, { user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const prompts = await prisma.prompt.findMany({ where: { tenantId }, select: promptSelect });
	return NextResponse.json(prompts);
});

export const POST = withPermission({ prompt: ['create'] })(async (req, { user }) => {
	const tenantId = await callerTenantId(user.id);
	if (!tenantId) return noOrganisation();
	const prisma = getPrisma();
	const body = await req.json();
	const prompt = await prisma.prompt.create({
		data: {
			tenantId,
			content: body.content ?? '',
		},
		select: promptSelect,
	});
	return NextResponse.json(prompt, { status: 201 });
});
