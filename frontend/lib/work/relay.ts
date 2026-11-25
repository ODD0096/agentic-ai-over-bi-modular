// The Work API relay (Home, Work, the Cockpit, processes, projects, evidence, decisions, Work admin) to the Python API
// (auto_ontology/server/work/router.py). The caller is the resolved, signed-in user; the gateway signs their identity
// and sends nothing else about them: what they may do is decided by the API from its own Work roles, never from the
// login role, chat:use or anything the browser sends (spec §11, AC-18).
import type { ResolvedUser } from '@/auth/resolve-user';
import { buildInternalIdentityHeaders } from '@lib/internalIdentity';
import { sendHttpRequest } from '@core/http/client';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export async function relayWork(req: Request, user: ResolvedUser): Promise<Response> {
	const url = new URL(req.url);
	const headers: Record<string, string> = {
		Accept: 'application/json',
		...buildInternalIdentityHeaders(user.id),
	};
	const hasBody = req.method !== 'GET' && req.method !== 'DELETE';
	if (hasBody) headers['Content-Type'] = 'application/json';
	const upstream = await sendHttpRequest(`${PYTHON_API_URL}${url.pathname}${url.search}`, {
		method: req.method,
		headers,
		body: hasBody ? await req.text() : undefined,
		cache: 'no-store',
	});
	return new Response(await upstream.arrayBuffer(), {
		status: upstream.status,
		headers: {
			'Content-Type': upstream.headers.get('content-type') ?? 'application/json',
			'Cache-Control': 'private, no-store',
		},
	});
}
