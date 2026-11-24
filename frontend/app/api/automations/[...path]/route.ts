// Automation Center relay (schedules, triggers, tasks, approvals, audit log) to the Python API.
// The caller's identity and whether they are an administrator (who sees every task and the whole
// audit log, and may decide any approval) are decided here from the resolved user, never taken from
// the browser.
import { withPermission } from '@/auth/with-auth';
import type { ResolvedUser } from '@/auth/resolve-user';
import { userCan } from '@/auth/permissions';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

export const dynamic = 'force-dynamic';
const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

async function relay(req: Request, user: ResolvedUser): Promise<Response> {
	const url = new URL(req.url);
	const headers: Record<string, string> = {
		Accept: 'application/json',
		...buildInternalIdentityHeaders(user.id, { admin: userCan(user, { connection: ['manage'] }) }),
	};
	const hasBody = req.method !== 'GET' && req.method !== 'DELETE';
	if (hasBody) headers['Content-Type'] = 'application/json';
	let upstream: Response;
	try {
		upstream = await fetch(`${PYTHON_API_URL}${url.pathname}${url.search}`, {
			method: req.method,
			headers,
			body: hasBody ? await req.text() : undefined,
			cache: 'no-store',
		});
	} catch {
		return Response.json({ detail: 'The automation service could not be reached.' }, { status: 502 });
	}
	return new Response(await upstream.arrayBuffer(), {
		status: upstream.status,
		headers: {
			'Content-Type': upstream.headers.get('content-type') ?? 'application/json',
			'Cache-Control': 'private, no-store',
		},
	});
}

export const GET = withPermission({ catalog: ['read'] })((req, { user }) => relay(req, user));
export const POST = withPermission({ catalog: ['read'] })((req, { user }) => relay(req, user));
export const PUT = withPermission({ catalog: ['read'] })((req, { user }) => relay(req, user));
export const PATCH = withPermission({ catalog: ['read'] })((req, { user }) => relay(req, user));
export const DELETE = withPermission({ catalog: ['read'] })((req, { user }) => relay(req, user));
