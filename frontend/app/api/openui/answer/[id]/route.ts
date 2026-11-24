// The stored OpenUI page of one chat answer, if it was composed before.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

// The backend answers only the person whose answer it is (roadmap spec 0.3).
export const GET = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
