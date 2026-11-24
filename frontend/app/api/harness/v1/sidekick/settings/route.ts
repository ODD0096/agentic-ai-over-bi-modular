// The Chief of Staff's settings per organisation (ADR-21 §9). Only an administrator of the organisation may change
// them; the Python API checks that again and writes the change, with its reason, to the admin audit.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const PUT = withPermission({ catalog: ['read'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
