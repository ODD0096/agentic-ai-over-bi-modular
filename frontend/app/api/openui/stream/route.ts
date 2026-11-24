// Compose an OpenUI page while the model writes it, relayed as an NDJSON stream.
//
// The system prompt is generated here by the OpenUI catalogue itself (library.prompt), from the
// same component definitions the browser renders with, so the model is told exactly what draws.
// The client sends only what it wants (kind, request, ids, answer rows); it cannot set the prompt.
import { withPermission } from '@/auth/with-auth';
import { createLibrary, defineComponent, markReactive } from '@openuidev/lang-core';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';
import { answerPromptOptions, buildLibrary, dashboardPromptOptions, type Renderers } from '@/lib/openui/library';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';
const stub = new Proxy({}, { get: () => () => null }) as unknown as Renderers;
// The same catalogue as the browser's, built with the React-free core, for its system prompt.
const library = buildLibrary(stub, {
	defineComponent,
	createLibrary,
	reactive: (schema) => {
		markReactive(schema);
		return schema;
	},
});

type Body = {
	kind: 'dashboard' | 'edit' | 'answer';
	request: string;
	dashboard_id?: number;
	message_id?: string;
	rows?: Record<string, unknown>[];
};

// System prompts are built once and kept: the catalogue does not change while the app runs, and the
// dataset columns only change with a new release of the data model.
const PROMPT_TTL_MS = 30 * 60 * 1000;
const promptCache = new Map<string, { at: number; text: string }>();
function cached(key: string, build: () => string): string {
	const hit = promptCache.get(key);
	if (hit && Date.now() - hit.at < PROMPT_TTL_MS) return hit.text;
	const text = build();
	if (promptCache.size > 200) promptCache.clear();
	promptCache.set(key, { at: Date.now(), text });
	return text;
}

let columnsCache: { at: number; cols: Record<string, string[]> } | null = null;
async function datasetColumns(userId: string): Promise<Record<string, string[]>> {
	if (columnsCache && Date.now() - columnsCache.at < PROMPT_TTL_MS) return columnsCache.cols;
	// every backend call names its caller (roadmap spec 0.4)
	const res = await fetch(`${PYTHON_API_URL}/api/ecl-dashboard/datasets`, {
		headers: { Accept: 'application/json', ...buildInternalIdentityHeaders(userId) },
	});
	const data = (await res.json()) as Record<string, Record<string, unknown>[]>;
	const cols = Object.fromEntries(Object.entries(data).map(([k, rows]) => [k, rows[0] ? Object.keys(rows[0]) : []]));
	columnsCache = { at: Date.now(), cols };
	return cols;
}

export const POST = withPermission({ chat: ['use'] })(async (req, { user }) => {
	const body = (await req.json()) as Body;
	if (!body?.kind || !body.request?.trim()) {
		return Response.json({ error: 'kind and request are required' }, { status: 400 });
	}
	let system: string;
	if (body.kind === 'answer') {
		const rows = Array.isArray(body.rows) ? body.rows : [];
		const cols = rows[0] ? Object.keys(rows[0]) : [];
		system = cached(`answer:${JSON.stringify(rows[0] ?? {})}`, () => library.prompt(answerPromptOptions(cols, rows[0] ?? {})));
	} else {
		const cols = await datasetColumns(user.id);
		system = cached(`${body.kind}`, () => library.prompt({ ...dashboardPromptOptions(cols), editMode: body.kind === 'edit' }));
	}
	const upstream = await fetch(`${PYTHON_API_URL}/api/openui/stream`, {
		method: 'POST',
		// the identity lets the API apply the reader's remembered chart preference (Memory)
		headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson', ...buildInternalIdentityHeaders(user.id) },
		body: JSON.stringify({ ...body, system }),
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
