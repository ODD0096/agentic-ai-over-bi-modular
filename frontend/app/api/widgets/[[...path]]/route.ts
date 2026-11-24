// The Widget Registry and Library (Step 02), relayed to the Python API with the signed-in person's identity. The API
// reads their organisation from it (never from the body), checks every permission and data scope again, and answers
// 404 everywhere when the registry is switched off (WIDGET_REGISTRY).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const POST = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const PATCH = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const DELETE = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
