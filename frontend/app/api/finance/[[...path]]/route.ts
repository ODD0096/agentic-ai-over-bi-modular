// The Financial Baseline (Step 05), relayed to the Python API with the signed-in person's identity. The API reads
// their organisation from it (never from the body) and re-checks the FP&A scope on every call; it answers 503 when the
// baseline façade is switched off (FF_BASELINE_V1=0).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const POST = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
