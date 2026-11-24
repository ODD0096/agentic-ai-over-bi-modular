import type { Metadata } from 'next';
import { Suspense } from 'react';
import { requireUser } from '@/auth/auth-guards';
import { SpacesView } from '@/components/canvas/SpacesView';

export const metadata: Metadata = { title: 'Canvas' };

export default async function SpacesPage() {
	await requireUser();
	return (
		<Suspense>
			<SpacesView />
		</Suspense>
	);
}
