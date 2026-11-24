// The Chief of Staff and its team for Admin → Agents (ADR-21), relayed to the Python API with the person's identity.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

// The harness can be off on a server (its routes answer 404): then there is no team to show, which is not an error.
export const GET = withPermission({ catalog: ['read'] })(async (req, { user }) => {
	const res = await proxyToBackend(req, { userId: user.id });
	return res.status === 404 ? Response.json({ agents: [], off: true }) : res;
});
