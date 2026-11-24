// Your exports (the files the app made for you, each with its task): listed on Spaces → Exports and downloaded again,
// relayed to the Python API with your identity; the API only ever serves the signed-in person's own files.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) =>
	proxyToBackend(req, { userId: user.id }),
);
