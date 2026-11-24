// The realtime voice API (auto_ontology/server/voice): config, a session for the signed-in person, ending it.
// Relayed with the signed identity (lib/work/relay.ts). The WebSocket itself cannot go through Next.js: the session
// response gets the gateway's public address (server-side VOICE_PUBLIC_WS_BASE, never an internal one; the speech
// server's address stays in the API) and the browser connects there with its one-use grant.
import { withPermission } from '@/auth/with-auth';
import { relayWork } from '@/lib/work/relay';

export const dynamic = 'force-dynamic';

const WS_BASE = process.env.VOICE_PUBLIC_WS_BASE ?? 'ws://localhost:3011';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));

export const POST = withPermission({ chat: ['use'] })(async (req, { user }) => {
	const res = await relayWork(req, user);
	if (!new URL(req.url).pathname.endsWith('/api/voice/session') || res.status !== 200) return res;
	const body = (await res.json()) as { ws_path: string } & Record<string, unknown>;
	return Response.json(
		{ ...body, ws_url: `${WS_BASE}${body.ws_path}` },
		{ headers: { 'Cache-Control': 'private, no-store' } },
	);
});
