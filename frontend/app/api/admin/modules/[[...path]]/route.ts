// Relayed to the Work API with the signed-in person's identity (lib/work/relay.ts): a module's own workflows for
// Admin → Modules (read-only); the API checks process:configure.
import { withPermission } from '@/auth/with-auth';
import { relayWork } from '@/lib/work/relay';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
