import type { Metadata } from 'next';
import { Suspense } from 'react';
import { requireUser } from '@/auth/auth-guards';
import { LegacyOrRedirect } from '@/components/packs/LegacyOrRedirect';
import { PackDashboard } from '@/components/packs/PackDashboard';

export const metadata: Metadata = { title: 'Peer Benchmarking' };

// a Budgeting & FP&A dashboard, drawn like every other dashboard (switcher, tiles, Analyse), with its tools below
export default async function Page() {
	await requireUser();
	return (
		<Suspense>
			<LegacyOrRedirect to="/dashboards/fpa-statements">
				<PackDashboard dashId="peer-benchmarking" />
			</LegacyOrRedirect>
		</Suspense>
	);
}
