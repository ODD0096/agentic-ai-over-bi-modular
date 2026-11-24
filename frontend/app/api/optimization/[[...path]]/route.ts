// The Decision Optimization Engine (spec 02), relayed to the Python API with the signed-in person's identity. The API
// reads their organisation from it (never from the body) and checks the FP&A scope and the optimization permissions
// again on every call; it answers 503 when a capability is switched off (FF_OPTIMIZATION_*_ENABLED=0).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const POST = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
