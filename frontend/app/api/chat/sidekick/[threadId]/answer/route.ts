// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

// Proxies the person's reply to a waiting Sidekick run (ADR-21) to FastAPI and streams the rest of the run back,
// like /api/chat/completions. The identity goes over the private upstream hop; the run's owner is checked there.

import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const THREAD = /^sk_[0-9a-f]{32}$/;

type Ctx = { params: Promise<{ threadId: string }> };

export const POST = withPermission<Ctx>({ chat: ['use'] })(async (req, { user, params }) => {
	const { threadId } = await params;
	if (!THREAD.test(threadId)) return new Response('Not found', { status: 404 });
	let upstream: Response;
	try {
		upstream = await fetch(`${PYTHON_API_URL}/api/chat/sidekick/${threadId}/answer`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json',
				Accept: 'text/event-stream',
				...buildInternalIdentityHeaders(user.id),
			},
			body: await req.text(),
		});
	} catch {
		return new Response('Backend connection failed', { status: 502 });
	}
	if (!upstream.ok || !upstream.body) {
		return new Response(await upstream.text().catch(() => ''), {
			status: upstream.status || 502,
			headers: { 'Content-Type': upstream.headers.get('content-type') ?? 'text/plain' },
		});
	}
	return new Response(upstream.body, {
		status: 200,
		headers: {
			'Content-Type': 'text/event-stream; charset=utf-8',
			'Cache-Control': 'no-cache, no-transform',
			Connection: 'keep-alive',
			'X-Accel-Buffering': 'no',
		},
	});
});
