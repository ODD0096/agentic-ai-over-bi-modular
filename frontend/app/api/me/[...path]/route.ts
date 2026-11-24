// Personalisation relay (profile, dots, skills, memories, learning) to the Python API.
// The caller's identity and whether they are an administrator (who alone writes business
// memories) are decided here from the resolved user, never taken from the browser.
import { withPermission } from '@/auth/with-auth';
import type { ResolvedUser } from '@/auth/resolve-user';
import { userCan } from '@/auth/permissions';
import { backendUnavailable, fetchBackend } from '@/lib/backendFetch';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

export const dynamic = 'force-dynamic';
const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

async function relay(req: Request, user: ResolvedUser): Promise<Response> {
	const url = new URL(req.url);
	const headers: Record<string, string> = {
		Accept: 'application/json',
		...buildInternalIdentityHeaders(user.id, {
			admin: userCan(user, { connection: ['manage'] }),
		}),
	};
	const hasBody = req.method !== 'GET' && req.method !== 'DELETE';
	if (hasBody) headers['Content-Type'] = 'application/json';
	const upstream = await fetchBackend(`${PYTHON_API_URL}${url.pathname}${url.search}`, {
		method: req.method,
		headers,
		body: hasBody ? await req.text() : undefined,
		cache: 'no-store',
	});
	if (!upstream) return backendUnavailable();
	return new Response(await upstream.arrayBuffer(), {
		status: upstream.status,
		headers: {
			'Content-Type': upstream.headers.get('content-type') ?? 'application/json',
			'Cache-Control': 'private, no-store',
		},
	});
}

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const PUT = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const POST = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const PATCH = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const DELETE = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
