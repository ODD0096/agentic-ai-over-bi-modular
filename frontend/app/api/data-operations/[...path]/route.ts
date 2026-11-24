// Admin → Data operations' steps (connect a source, discover it, define, run and publish a pipeline, a Dagster run's
// state), relayed to the Python API with the signed-in person's identity; the API answers administrators only.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
export const POST = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
