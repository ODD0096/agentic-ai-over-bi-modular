// The tools a person can choose in the chat composer, and their saved choice (ADR-20), relayed to the Python API with
// their identity. The API decides what may be chosen (Admin → Tools) and enforces the choice on every question.
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const PUT = withPermission({ chat: ['use'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
