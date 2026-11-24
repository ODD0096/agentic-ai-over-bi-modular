// Budget submissions (Step 07), relayed to the Python API with the signed-in person's identity. The API reads their
// organisation from it (never from the body), re-checks the FP&A scope and the unit ownership on every call and answers
// 503 when budget submissions are switched off (FF_BUDGET_SUBMISSIONS_V1=0). G2 and G3 are Work approvals
// (/api/work/...), never a call here.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const POST = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
