// The files of an agent task: its written report as Word, PowerPoint or Excel (the same builders as a
// canvas synthesis, lib/synth), or the dashboard PowerPoint the agent prepared: the organisation's own deck,
// built by the API from its dashboards (pptx_b64); deliverables from before 8 Nov 2026 hold the older report
// content and are still built here (lib/report/deck.ts).
// The API checks the caller may see the task; identity comes from the session, never the browser.
import { withPermission } from '@/auth/with-auth';
import type { ResolvedUser } from '@/auth/resolve-user';
import { userCan } from '@/auth/permissions';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';
import { buildDeck } from '@/lib/report/deck';
import { localizeReport } from '@/lib/report/money';
import type { ReportContent } from '@/lib/report/types';
import { buildDocx } from '@/lib/synth/docx';
import { buildPptx } from '@/lib/synth/pptx';
import { fileName } from '@/lib/synth/style';
import type { SynthContent, SynthFormat } from '@/lib/synth/types';
import { buildXlsx } from '@/lib/synth/xlsx';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';
export const maxDuration = 180;

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';
const TYPES: Record<SynthFormat, string> = {
	docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
	pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
	xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
};
// a dashboard PowerPoint the API built for the organisation (agent_tasks.dashboard_report)
type DeckPayload = { pptx_b64: string; file_name?: string; as_of: string };
const BUILD: Record<SynthFormat, (c: SynthContent) => Promise<Uint8Array>> = { docx: buildDocx, pptx: buildPptx, xlsx: buildXlsx };

const headersFor = (user: ResolvedUser) => ({
	Accept: 'application/json',
	...buildInternalIdentityHeaders(user.id, { admin: userCan(user, { connection: ['manage'] }) }),
});

async function upstreamJson<T>(path: string, user: ResolvedUser): Promise<{ ok: true; data: T } | { ok: false; res: Response }> {
	let r: Response;
	try {
		r = await fetch(`${PYTHON_API_URL}${path}`, { headers: headersFor(user), cache: 'no-store' });
	} catch {
		return { ok: false, res: Response.json({ error: 'The task service could not be reached.' }, { status: 502 }) };
	}
	if (!r.ok) {
		const detail = await r
			.json()
			.then((j: { detail?: unknown }) => (typeof j.detail === 'string' ? j.detail : ''))
			.catch(() => '');
		const status = [400, 401, 403, 404].includes(r.status) ? r.status : 502;
		return { ok: false, res: Response.json({ error: detail || 'The file could not be prepared.' }, { status }) };
	}
	return { ok: true, data: (await r.json()) as T };
}

function attachment(file: Uint8Array, name: string, type: string): Response {
	const ascii = name.replace(/[^\x20-\x7E]+/g, '').replace(/"/g, '').trim() || 'task-file';
	return new Response(new Uint8Array(file), {
		status: 200,
		headers: {
			'Content-Type': type,
			'Content-Disposition': `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(name)}`,
			'Cache-Control': 'private, no-store',
		},
	});
}

export const GET = withPermission({ chat: ['use'] })(async (req, { user }) => {
	const url = new URL(req.url);
	const format = url.searchParams.get('format') ?? 'docx';
	const lang = url.searchParams.get('lang') === 'ar' ? 'ar' : 'en';

	// the dashboard PowerPoint the agent prepared
	if (format === 'dashboard') {
		const id = Number(url.searchParams.get('deliverable'));
		if (!Number.isInteger(id) || id <= 0) return Response.json({ error: 'No such file.' }, { status: 400 });
		const got = await upstreamJson<{ payload: ReportContent | DeckPayload }>(`/api/agent-tasks/deliverables/${id}`, user);
		if (!got.ok) return got.res;
		const payload = got.data.payload;
		if ('pptx_b64' in payload && typeof payload.pptx_b64 === 'string') {
			return attachment(Buffer.from(payload.pptx_b64, 'base64'), payload.file_name || `Dashboard report ${payload.as_of}.pptx`, TYPES.pptx);
		}
		try {
			const legacy = payload as ReportContent;
			const deck = await buildDeck(localizeReport(legacy, legacy.money));
			const meta = legacy.meta;
			return attachment(deck, `Dashboard report ${meta.as_of}${meta.lang === 'ar' ? '-ar' : ''}.pptx`, TYPES.pptx);
		} catch (err) {
			return Response.json({ error: `The slides could not be built: ${err instanceof Error ? err.message : String(err)}` }, { status: 500 });
		}
	}

	// the task's own report as Word, PowerPoint or Excel
	const task = Number(url.searchParams.get('task'));
	if (!Number.isInteger(task) || task <= 0 || !(format === 'docx' || format === 'pptx' || format === 'xlsx')) {
		return Response.json({ error: 'A task and a format (docx, pptx or xlsx) are required.' }, { status: 400 });
	}
	const got = await upstreamJson<SynthContent>(`/api/agent-tasks/${task}/synthesis?format=${format}&lang=${lang}`, user);
	if (!got.ok) return got.res;
	try {
		const file = await BUILD[format](got.data);
		return attachment(file, fileName(got.data.synthesis?.title || got.data.page.title, format, lang), TYPES[format]);
	} catch (err) {
		return Response.json({ error: `The file could not be built: ${err instanceof Error ? err.message : String(err)}` }, { status: 500 });
	}
});
