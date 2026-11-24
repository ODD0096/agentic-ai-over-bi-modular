// The PowerPoint report of the dashboard for the current filters, as a .pptx download.
//
// The Python API returns the report content (figures, AI narrative written to the reader's report skill,
// sources and method); this route builds the deck from it (lib/report/deck.ts) and returns the file.
// The reader's identity is forwarded so their own report skill and remembered chart preference apply.
import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';
import { buildDeck } from '@/lib/report/deck';
import { localizeReport } from '@/lib/report/money';
import type { ReportContent } from '@/lib/report/types';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';
const PERIODS = new Set(['mom', '3m', 'qtd', 'ytd']);

export const GET = withPermission({ catalog: ['read'] })(async (req, { user }) => {
	const url = new URL(req.url);
	const period = url.searchParams.get('period') ?? 'qtd';
	const body = {
		region: url.searchParams.get('region') || 'all',
		product: url.searchParams.get('product') || 'all',
		period: PERIODS.has(period) ? period : 'qtd',
		lang: url.searchParams.get('lang') === 'ar' ? 'ar' : 'en',
	};
	let upstream: Response;
	try {
		upstream = await fetch(`${PYTHON_API_URL}/api/ecl-dashboard/report/content`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...buildInternalIdentityHeaders(user.id) },
			body: JSON.stringify(body),
			cache: 'no-store',
		});
	} catch {
		return Response.json({ error: 'The report service could not be reached.' }, { status: 502 });
	}
	if (!upstream.ok) {
		const detail = await upstream
			.json()
			.then((j: { detail?: unknown }) => (typeof j.detail === 'string' ? j.detail : ''))
			.catch(() => '');
		return Response.json({ error: detail || 'The report could not be written.' }, { status: upstream.status === 503 ? 503 : 502 });
	}
	const content = (await upstream.json()) as ReportContent;
	let deck: Uint8Array;
	try {
		deck = await buildDeck(localizeReport(content, content.money));
	} catch (err) {
		return Response.json({ error: `The slides could not be built: ${err instanceof Error ? err.message : String(err)}` }, { status: 500 });
	}
	const name = `ECL-report-${content.meta.as_of}${content.meta.lang === 'ar' ? '-ar' : ''}.pptx`;
	return new Response(new Uint8Array(deck), {
		status: 200,
		headers: {
			'Content-Type': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
			'Content-Disposition': `attachment; filename="${name}"`,
			'Cache-Control': 'private, no-store',
		},
	});
});
