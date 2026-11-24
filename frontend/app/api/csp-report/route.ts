// Where browsers report content security policy violations (proxy.ts, report-uri). Logged on the server so a
// policy that blocks part of a page shows up in the logs instead of only in someone's console (roadmap spec 0.2).
// Public by necessity (the browser sends it without credentials); it only writes a bounded log line.
import { withPublic } from '@/auth/with-auth';

const MAX_BODY = 8 * 1024;
const clip = (v: unknown, n = 200): string => String(v ?? '').slice(0, n).replace(/[\r\n]+/g, ' ');

export const POST = withPublic(async (req: Request) => {
	const text = (await req.text()).slice(0, MAX_BODY);
	try {
		const body = JSON.parse(text) as { 'csp-report'?: Record<string, unknown> };
		const r = body['csp-report'] ?? {};
		let page = '';
		try {
			page = new URL(String(r['document-uri'] ?? '')).pathname;
		} catch {
			/* not a URL */
		}
		console.warn(
			`[csp] ${clip(r['effective-directive'] ?? r['violated-directive'], 60)} blocked ${clip(r['blocked-uri'])} on ${clip(page)} (${clip(r['source-file'])}:${clip(r['line-number'], 10)})`,
		);
	} catch {
		/* not a report */
	}
	return new Response(null, { status: 204 });
});
