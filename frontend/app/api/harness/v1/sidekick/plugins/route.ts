// The plugins the Chief of Staff and its team could work with, for Admin → Agents → Plugins (the Agent Studio), relayed
// to the Python API with the person's identity. A request to connect one is a settings change (../settings).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

// The harness can be off on a server (its routes answer 404): then there are no plugins to show, which is not an error.
export const GET = withPermission({ catalog: ['read'] })(async (req, { user }) => {
	const res = await proxyToBackend(req, { userId: user.id });
	return res.status === 404 ? Response.json({ plugins: [], off: true }) : res;
});
