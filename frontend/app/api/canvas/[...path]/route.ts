// Canvas, Pages and Spaces relay to the Python API with the caller's identity; the API checks
// space membership on every read and write. (token/ and export/ have routes of their own.)
import { withPermission } from '@/auth/with-auth';
import type { ResolvedUser } from '@/auth/resolve-user';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

export const dynamic = 'force-dynamic';
const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

async function relay(req: Request, user: ResolvedUser): Promise<Response> {
	const url = new URL(req.url);
	const headers: Record<string, string> = { Accept: 'application/json', ...buildInternalIdentityHeaders(user.id) };
	const hasBody = req.method !== 'GET' && req.method !== 'DELETE';
	if (hasBody) headers['Content-Type'] = 'application/json';
	const upstream = await fetch(`${PYTHON_API_URL}${url.pathname}${url.search}`, {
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

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const POST = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const PUT = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const PATCH = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
export const DELETE = withPermission({ chat: ['use'] })((req, { user }) => relay(req, user));
