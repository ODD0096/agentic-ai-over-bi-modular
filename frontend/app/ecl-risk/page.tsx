import { redirect } from 'next/navigation';
import { getCurrentSession } from '@/auth/auth-guards';
import { getTenant } from '@/lib/tenant/server';

// The credit-risk dashboard is now the Credit risk module on the shared dashboard engine (8 Nov 2026). Old links,
// such as /ecl-risk?tile=countries from saved answers, open the same tile there. The former page
// (components/eclRiskPage) is kept in the code base as the reference it was ported from.
export default async function EclRiskPage({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
	const sp = await searchParams;
	const session = await getCurrentSession();
	const tenant = await getTenant(session?.user.id ?? '');
	const q = new URLSearchParams();
	if (sp.tile) q.set('tile', sp.tile);
	// only an organisation with the credit-risk module has that dashboard; everyone else goes to their own
	const target = (tenant?.modules ?? []).includes('credit_risk') ? '/dashboards/credit-risk' : '/dashboards';
	redirect(`${target}${q.size ? `?${q}` : ''}`);
}
