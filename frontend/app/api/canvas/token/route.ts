// A collab token for one page: the API says whether this person may open (and change) it; the token
// says so to the collab server, which accepts only this page and connects viewers read-only.
import { withPermission } from '@/auth/with-auth';
import { buildInternalIdentityHeaders } from '@/lib/internalIdentity';
import { collabToken, collabUrl } from '@/lib/canvas/token';

export const dynamic = 'force-dynamic';
const PYTHON_API_URL = process.env.PYTHON_API_URL ?? 'http://127.0.0.1:3001';

export const GET = withPermission({ chat: ['use'] })(async (req, { user }) => {
	const page = Number(new URL(req.url).searchParams.get('page'));
	if (!Number.isInteger(page) || page <= 0) return Response.json({ error: 'page is required' }, { status: 400 });
	const res = await fetch(`${PYTHON_API_URL}/api/canvas/pages/${page}/access`, {
		headers: { Accept: 'application/json', ...buildInternalIdentityHeaders(user.id) },
		cache: 'no-store',
	});
	if (!res.ok) return Response.json({ error: 'The page is not reachable' }, { status: 502 });
	const access = (await res.json()) as { can_read: boolean; can_edit: boolean; name: string };
	if (!access.can_read) return Response.json({ error: 'No such page' }, { status: 404 });
	const token = await collabToken({ userId: user.id, name: access.name, pageId: page, canEdit: access.can_edit });
	return Response.json(
		{ token, url: collabUrl(req), can_edit: access.can_edit, name: access.name },
		{ headers: { 'Cache-Control': 'private, no-store' } },
	);
});
