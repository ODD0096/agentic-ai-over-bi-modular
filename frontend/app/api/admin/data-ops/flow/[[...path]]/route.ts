// Admin → Data & AI Flow Explorer, relayed with the signed-in person's identity (lib/work/relay.ts); the API admits only
// an administrator of the person's own organisation (auto_ontology/server/flow/router.py).
import { withPermission } from '@/auth/with-auth';
import { relayWork } from '@/lib/work/relay';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
export const POST = withPermission({ chat: ['use'] })((req, { user }) => relayWork(req, user));
