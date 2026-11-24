// FP&A cockpit Scenario Planning, relayed to the Python API with the signed-in person's identity. The API reads their
// organisation from it (never from the body), checks that it uses the cockpit, and records every what-if in the audit
// trail; a what-if is never written to a plan version.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const POST = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
