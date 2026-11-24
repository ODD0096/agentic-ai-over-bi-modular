// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// The Sidekick's steps and waiting card per answer of the caller's own conversation (ADR-21), so a reload shows
// them again. Ownership is checked by FastAPI against the conversation's user.

import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export const dynamic = 'force-dynamic';

type Ctx = { params: Promise<{ id: string }> };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const GET = withPermission<Ctx>({ chat: ['use'] })(async (_req, { user, params }) => {
	const { id } = await params;
	if (!UUID.test(id)) return Response.json({ messages: {} });
	try {
		const upstream = await fetch(`${PYTHON_API_URL}/api/chat/sidekick/conversations/${id}`, {
			headers: buildInternalIdentityHeaders(user.id),
		});
		if (!upstream.ok) return Response.json({ messages: {} });
		return Response.json(await upstream.json());
	} catch {
		return Response.json({ messages: {} });
	}
});
