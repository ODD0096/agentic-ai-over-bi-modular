// Agent Store (owner, 20 Nov 2026): the data objects an agent's rights can be narrowed to, and the versions of agents,
// skills and tools; relayed with the signed-in person's identity (lib/work/relay.ts), the API checks the administrator.
import { withPermission } from '@/auth/with-auth';
import { relayWork } from '@/lib/work/relay';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
