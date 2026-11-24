// ECL Narrator dashboard: overview, tile insights, datasets and custom OpenUI dashboards, relayed to the Python API with the caller's
// identity (AI Insights are written with the reader's own skill, the report with the report dot's).
import { withPermission } from '@/auth/with-auth';
import { proxyToBackend } from '@/auth/proxy-backend';

export const dynamic = 'force-dynamic';

export const GET = withPermission({ catalog: ['read'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const POST = withPermission({ catalog: ['read'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
export const DELETE = withPermission({ catalog: ['read'] })((req, { user }) => proxyToBackend(req, { userId: user.id }));
