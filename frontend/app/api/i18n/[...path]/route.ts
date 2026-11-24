// Arabic: the organisation's English -> Arabic dictionary, translation of new interface words, and Arabic
// questions to English. Every call needs a signed-in person; the backend scopes the dictionary to their
// organisation (security review of 11 Nov 2026, S1; roadmap spec 0.1).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const POST = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
