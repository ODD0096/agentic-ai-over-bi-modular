import type { Metadata } from 'next';
import { Suspense } from 'react';
import { RouteSkeleton } from '@/components/motion/RouteSkeleton';
import { LegacyOrRedirect, type LegacySearchParams } from '@/components/packs/LegacyOrRedirect';
import { PackDashboard } from '@/components/packs/PackDashboard';

export const metadata: Metadata = { title: 'Planning' };

// a Budgeting & FP&A dashboard, drawn like every other dashboard (switcher, tiles, Analyse), with its tools below
export default async function Page({ searchParams }: { searchParams: LegacySearchParams }) {
	return (
		<Suspense fallback={<RouteSkeleton />}>
			<LegacyOrRedirect searchParams={searchParams} to="/dashboards/fpa-scenarios">
				<PackDashboard dashId="planning" />
			</LegacyOrRedirect>
		</Suspense>
	);
}
