// Dagster's own web UI, relayed under /dagster (production review, 22 Nov 2026). Dagster has no sign-in of its own
// and shows every organisation's assets and runs, so it is not published on the host: this route is the only way in,
// behind the app's sign-in, for platform administrators only (the API decides: GET /api/data-operations/dagster/access).
// The web server runs with --path-prefix /dagster, so paths pass through unchanged.
import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

export const dynamic = 'force-dynamic';

const DAGSTER = (process.env.DAGSTER_INTERNAL_URL ?? 'http://127.0.0.1:3070').replace(/\/$/, '');
const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';
// the UI loads many files: the answer is kept a minute per person
const TTL_MS = 60_000;
const decided = new Map<string, { ok: boolean; at: number }>();

async function mayOpen(userId: string): Promise<boolean> {
	const hit = decided.get(userId);
	if (hit && Date.now() - hit.at < TTL_MS) return hit.ok;
	let ok = false;
	try {
		const r = await fetch(`${PYTHON_API_URL}/api/data-operations/dagster/access`, {
			headers: { Accept: 'application/json', ...buildInternalIdentityHeaders(userId) },
			cache: 'no-store',
		});
		ok = r.ok && ((await r.json()) as { full_ui?: boolean }).full_ui === true;
	} catch {
		ok = false;
	}
	decided.set(userId, { ok, at: Date.now() });
	return ok;
}

// the app's own cookies and credentials never reach Dagster; hop-by-hop headers are not relayed
const DROP_REQUEST = new Set([
	'host',
	'cookie',
	'authorization',
	'connection',
	'content-length',
	'accept-encoding',
]);
const DROP_RESPONSE = new Set([
	'content-encoding',
	'content-length',
	'transfer-encoding',
	'connection',
	'set-cookie',
]);

const relay = withPermission({ catalog: ['read'] })(async (req, { user }) => {
	if (!(await mayOpen(user.id)))
		return new Response('Dagster’s own interface is for platform administrators.', {
			status: 403,
		});
	const url = new URL(req.url);
	const headers = new Headers();
	req.headers.forEach((v, k) => {
		if (!DROP_REQUEST.has(k.toLowerCase()) && !k.toLowerCase().startsWith('x-auto-ontology'))
			headers.set(k, v);
	});
	const hasBody = req.method !== 'GET' && req.method !== 'HEAD';
	let r: Response;
	try {
		r = await fetch(`${DAGSTER}${url.pathname}${url.search}`, {
			method: req.method,
			headers,
			body: hasBody ? await req.arrayBuffer() : undefined,
			redirect: 'manual',
			cache: 'no-store',
		});
	} catch {
		return new Response('Dagster is not reachable.', { status: 503 });
	}
	const out = new Headers();
	r.headers.forEach((v, k) => {
		if (!DROP_RESPONSE.has(k.toLowerCase())) out.set(k, v);
	});
	return new Response(r.body, { status: r.status, headers: out });
});

export const GET = relay;
export const POST = relay;
