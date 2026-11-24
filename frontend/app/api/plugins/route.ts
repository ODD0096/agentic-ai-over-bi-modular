// The plugins and their state for the signed-in person.
import { withPermission } from '@/auth/with-auth';
import { callBackend, relay } from './backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })(async (req, { user }) => relay(await callBackend(req, user, '')));
