// Relayed to the Work API with the signed-in person's identity (lib/work/relay.ts); the API checks that they administer
// this organisation before it shows or changes the Morning brief default prompt.
import { withPermission } from '@/auth/with-auth';
import { relayWork } from '@/lib/work/relay';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
export const POST = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
