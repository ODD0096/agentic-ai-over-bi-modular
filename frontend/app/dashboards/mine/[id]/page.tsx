import { Suspense } from 'react';
import { RouteSkeleton } from '@/components/motion/RouteSkeleton';
import { requireUser } from '@/auth/auth-guards';
import { PackDashboard } from '@/components/packs/PackDashboard';

// A dashboard a person made from their organisation's tiles (their own, or one a colleague shared).
export default async function CustomDashboardPage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	return (
		<Suspense fallback={<RouteSkeleton />}>
			<PackDashboard customId={id} />
		</Suspense>
	);
}
