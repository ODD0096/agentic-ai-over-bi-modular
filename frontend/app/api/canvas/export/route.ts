// Synthesise a canvas page into a Word report, a PowerPoint or an Excel workbook, as a download.
//
// The Python API reads the page (with the caller's access checked), shapes the saved answers and writes the grounded
// synthesis to the reader's report skill (auto_ontology/server/ecl_dashboard/synth.py); this route builds the file
// from it (lib/synth) and returns it. The reader's identity is forwarded from the session, never from the browser.
import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';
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
const BUILD: Record<SynthFormat, (c: SynthContent) => Promise<Uint8Array>> = {
	docx: buildDocx,
	pptx: buildPptx,
	xlsx: buildXlsx,
};

export const GET = withPermission({ catalog: ['read'] })(async (req, { user }) => {
	const url = new URL(req.url);
	const page = Number(url.searchParams.get('page'));
	const raw = url.searchParams.get('format') ?? 'docx';
	const format: SynthFormat | null =
		raw === 'docx' || raw === 'pptx' || raw === 'xlsx' ? raw : null;
	if (!Number.isInteger(page) || page <= 0 || !format) {
		return Response.json(
			{ error: 'A page and a format (docx, pptx or xlsx) are required.' },
			{ status: 400 },
		);
	}
	const lang = url.searchParams.get('lang') === 'ar' ? 'ar' : 'en';
	let upstream: Response;
	try {
		upstream = await fetch(`${PYTHON_API_URL}/api/canvas/pages/${page}/synthesis`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json',
				Accept: 'application/json',
				...buildInternalIdentityHeaders(user.id),
			},
			body: JSON.stringify({ format, lang }),
			cache: 'no-store',
		});
	} catch {
		return Response.json(
			{ error: 'The synthesis service could not be reached.' },
			{ status: 502 },
		);
	}
	if (!upstream.ok) {
		const detail = await upstream
			.json()
			.then((j: { detail?: unknown }) => (typeof j.detail === 'string' ? j.detail : ''))
			.catch(() => '');
		const status = [400, 401, 403, 404, 503].includes(upstream.status) ? upstream.status : 502;
		return Response.json(
			{ error: detail || 'The synthesis could not be written.' },
			{ status },
		);
	}
	const content = (await upstream.json()) as SynthContent;
	let file: Uint8Array;
	try {
		file = await BUILD[format](content);
	} catch (err) {
		return Response.json(
			{
				error: `The file could not be built: ${err instanceof Error ? err.message : String(err)}`,
			},
			{ status: 500 },
		);
	}
	const name = fileName(content.synthesis?.title || content.page.title, format, lang);
	// kept with a task for the person, and on Spaces → Exports (owner, 19 Nov 2026); a file that cannot be kept still
	// downloads
	let kept: { id?: number; work_item_id?: string } = {};
	try {
		const title = name.replace(/\.[a-z]+$/i, '');
		const res = await fetch(
			`${PYTHON_API_URL}/api/exports?${new URLSearchParams({ title, format, source: 'canvas' })}`,
			{
				method: 'POST',
				headers: {
					'Content-Type': 'application/octet-stream',
					...buildInternalIdentityHeaders(user.id),
				},
				body: new Uint8Array(file),
				cache: 'no-store',
			},
		);
		if (res.ok) kept = await res.json();
	} catch {
		// the download goes on
	}
	const ascii =
		name
			.replace(/[^\x20-\x7E]+/g, '')
			.replace(/"/g, '')
			.trim() || `canvas.${format}`;
	return new Response(new Uint8Array(file), {
		status: 200,
		headers: {
			'Content-Type': TYPES[format],
			'Content-Disposition': `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(name)}`,
			'Cache-Control': 'private, no-store',
			...(kept.id
				? {
						'X-Export-File-Id': String(kept.id),
						'X-Export-Task-Id': String(kept.work_item_id),
					}
				: {}),
		},
	});
});
