// Data → Data Operations, relayed to the Python API with the signed-in person's identity. The API reads their
// organisation from it and answers administrators only; it reads, it changes nothing.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
