import { Suspense } from 'react';
import { PackDashboard } from '@/components/packs/PackDashboard';

// A dashboard a person made from their organisation's tiles (their own, or one a colleague shared).
export default async function CustomDashboardPage({ params }: { params: Promise<{ id: string }> }) {
	const { id } = await params;
	return (
		<Suspense>
			<PackDashboard customId={id} />
		</Suspense>
	);
}
