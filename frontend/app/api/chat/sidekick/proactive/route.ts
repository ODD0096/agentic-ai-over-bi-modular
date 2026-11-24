// What the Chief of Staff brings up by itself: the largest KPI movements with a recommended question (ADR-21).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
