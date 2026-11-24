// The stored Open Intelligent UI widget of one chat answer, if it was written before.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
