import { Suspense } from 'react';
import { RouteSkeleton } from '@/components/motion/RouteSkeleton';
import { requireUser } from '@/auth/auth-guards';
import { PackDashboard } from '@/components/packs/PackDashboard';

export default async function DashboardPage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	return (
		<Suspense fallback={<RouteSkeleton />}>
			<PackDashboard dashId={id} />
		</Suspense>
	);
}
