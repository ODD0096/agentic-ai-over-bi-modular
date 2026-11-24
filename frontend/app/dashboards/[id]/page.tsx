import { Suspense } from 'react';
import { PackDashboard } from '@/components/packs/PackDashboard';

export default async function DashboardPage({ params }: { params: Promise<{ id: string }> }) {
	const { id } = await params;
	return (
		<Suspense>
			<PackDashboard dashId={id} />
		</Suspense>
	);
}
