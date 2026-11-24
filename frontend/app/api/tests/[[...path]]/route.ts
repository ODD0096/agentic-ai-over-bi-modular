// Test cases and runs (expectations checked end to end by the test runner), and the user criteria
// (AI judge scores and people's ratings of runs and chat answers), relayed to the Python API with the
// caller's identity: a rating belongs to the person who gave it.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const POST = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const PUT = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const DELETE = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
