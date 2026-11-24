// Relayed to the Work API with the signed-in person's identity (lib/work/relay.ts); the API decides what they may do.
import { withPermission } from '@/auth/with-auth';
import { relayWork } from '@/lib/work/relay';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
export const POST = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
export const PUT = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
