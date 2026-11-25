import type { Metadata } from 'next';
import { Suspense } from 'react';
import { RouteSkeleton } from '@/components/motion/RouteSkeleton';
import { LegacyOrRedirect, type LegacySearchParams } from '@/components/packs/LegacyOrRedirect';
import { PackDashboard } from '@/components/packs/PackDashboard';

export const metadata: Metadata = { title: 'Actuals & Variance' };

// a Budgeting & FP&A dashboard, drawn like every other dashboard (switcher, tiles, Analyse), with its tools below
export default async function Page({ searchParams }: { searchParams: LegacySearchParams }) {
	return (
		<Suspense fallback={<RouteSkeleton />}>
			<LegacyOrRedirect searchParams={searchParams} to="/dashboards/fpa-performance">
				<PackDashboard dashId="actuals-variance" />
			</LegacyOrRedirect>
		</Suspense>
	);
}
