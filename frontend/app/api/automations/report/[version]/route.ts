// The PowerPoint of one stored report version (Automation Center). The deck was made by the one deck engine
// (packs/reports.build_deck) from the organisation's own dashboards when the task ran, and stored with its version,
// so an approved version always downloads exactly as it was approved. The API checks the organisation and who may
// see the version; this route only relays the file.
import { withPermission } from '@/auth/with-auth';
import { userCan } from '@/auth/permissions';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export const GET = withPermission({ catalog: ['read'] })(async (req, { user }) => {
	const id = new URL(req.url).pathname.split('/').pop() ?? '';
	if (!/^\d+$/.test(id)) return Response.json({ error: 'No such report version.' }, { status: 404 });
	let upstream: Response;
	try {
		upstream = await fetch(`${PYTHON_API_URL}/api/automations/versions/${id}/pptx`, {
			headers: {
				...buildInternalIdentityHeaders(user.id, { admin: userCan(user, { connection: ['manage'] }) }),
			},
			cache: 'no-store',
		});
	} catch {
		return Response.json({ error: 'The automation service could not be reached.' }, { status: 502 });
	}
	if (!upstream.ok) {
		const detail = await upstream
			.json()
			.then((j: { detail?: unknown }) => (typeof j.detail === 'string' ? j.detail : ''))
			.catch(() => '');
		return Response.json({ error: detail || 'The report version could not be read.' }, { status: upstream.status });
	}
	return new Response(await upstream.arrayBuffer(), {
		status: 200,
		headers: {
			'Content-Type': upstream.headers.get('content-type') ?? 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
			'Content-Disposition': upstream.headers.get('content-disposition') ?? `attachment; filename="report-v${id}.pptx"`,
			'Cache-Control': 'private, no-store',
		},
	});
});
