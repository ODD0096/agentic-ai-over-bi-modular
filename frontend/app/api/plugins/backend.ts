// The Plugins relay to the Python API. Unlike `proxyToBackend` it adds what only the server knows:
// the caller's identity, whether the caller is an administrator (checked here from the resolved
// role, never taken from the browser) and the OAuth callback address as the browser reaches this app.
import type { ResolvedUser } from '@/auth/resolve-user';
import { userCan } from '@/auth/permissions';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

/** The origin the browser used to reach this app (the OAuth redirect URI must match it exactly). */
export function appOrigin(req: Request): string {
	const url = new URL(req.url);
	const host = req.headers.get('host') ?? url.host;
	return `${url.protocol}//${host}`;
}

export const callbackUri = (req: Request) => `${appOrigin(req)}/api/plugins/callback`;

/** Administrators manage connections, and with them the organisation's app registrations. */
export const isAdmin = (user: ResolvedUser) => userCan(user, { connection: ['manage'] });

export async function callBackend(
	req: Request,
	user: ResolvedUser,
	path: string,
	init: { method?: string; body?: string } = {},
): Promise<Response> {
	const headers: Record<string, string> = {
		Accept: 'application/json',
		...buildInternalIdentityHeaders(user.id, { admin: isAdmin(user) }),
		'x-ecl-redirect-uri': callbackUri(req),
	};
	if (init.body !== undefined) headers['Content-Type'] = 'application/json';
	return fetch(`${PYTHON_API_URL}/api/plugins${path}`, {
		method: init.method ?? 'GET',
		headers,
		body: init.body,
		redirect: 'manual',
		cache: 'no-store',
	});
}

/** Relay the API's answer as it is, never cached by the browser. */
export async function relay(upstream: Response): Promise<Response> {
	return new Response(await upstream.arrayBuffer(), {
		status: upstream.status,
		headers: {
			'Content-Type': upstream.headers.get('content-type') ?? 'application/json',
			'Cache-Control': 'private, no-store',
		},
	});
}
