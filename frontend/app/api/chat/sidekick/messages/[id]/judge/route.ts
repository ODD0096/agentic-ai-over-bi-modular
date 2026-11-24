// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// LLM as a judge of one of the caller's Chief of Staff answers (owner, 19 Nov 2026): how the lead used each agent's
// answer, on a fixed rubric. FastAPI checks that the answer is the caller's own and records the judge's run.

import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

type Ctx = { params: Promise<{ id: string }> };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const POST = withPermission<Ctx>({ chat: ['use'] })(async (req, { user, params }) => {
	const { id } = await params;
	if (!UUID.test(id)) return Response.json({ detail: 'Not found' }, { status: 404 });
	try {
		const upstream = await fetch(`${PYTHON_API_URL}/api/chat/sidekick/messages/${id}/judge`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json',
				...buildInternalIdentityHeaders(user.id),
			},
			body: (await req.text()) || '{}',
		});
		return new Response(await upstream.text(), {
			status: upstream.status,
			headers: { 'Content-Type': upstream.headers.get('content-type') ?? 'application/json' },
		});
	} catch {
		return Response.json({ detail: 'Backend connection failed' }, { status: 502 });
	}
});
