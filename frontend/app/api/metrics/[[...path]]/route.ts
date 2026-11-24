// The organisation's metric registry (Admin → Data → Metrics), relayed to the Python API with the signed-in person's
// identity. The API reads their organisation from it; only an administrator of that organisation may propose or decide
// a change (checked there again).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const POST = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
