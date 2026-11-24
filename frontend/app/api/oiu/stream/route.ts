// Write a chat answer as an Open Intelligent UI widget, relayed as an NDJSON stream while the model
// writes it. The client sends only the question, the message id, the answer's rows and its language;
// the design skill and the checks live in the API (auto_ontology/server/ecl_dashboard/oiu.py).
import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

type Body = { question?: unknown; message_id?: unknown; rows?: unknown; lang?: unknown };

export const POST = withPermission({ chat: ['use'] })(async (req, { user }) => {
	let body: Body;
	try {
		body = (await req.json()) as Body;
	} catch {
		return Response.json({ error: 'A JSON body is required' }, { status: 400 });
	}
	const messageId = typeof body.message_id === 'string' ? body.message_id.trim().slice(0, 200) : '';
	const rows = Array.isArray(body.rows) ? body.rows.filter((r) => r && typeof r === 'object' && !Array.isArray(r)).slice(0, 200) : [];
	if (!messageId || !rows.length) {
		return Response.json({ error: 'message_id and rows are required' }, { status: 400 });
	}
	const upstream = await fetch(`${PYTHON_API_URL}/api/oiu/stream`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson', ...buildInternalIdentityHeaders(user.id) },
		body: JSON.stringify({
			question: typeof body.question === 'string' ? body.question.slice(0, 2000) : '',
			message_id: messageId,
			rows,
			lang: body.lang === 'ar' ? 'ar' : 'en',
		}),
		signal: req.signal,
	});
	return new Response(upstream.body, {
		status: upstream.status,
		headers: {
			'Content-Type': 'application/x-ndjson; charset=utf-8',
			'Cache-Control': 'private, no-store, no-transform',
			'X-Accel-Buffering': 'no',
		},
	});
});
