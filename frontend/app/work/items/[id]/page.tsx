import type { Metadata } from 'next';
import { Suspense } from 'react';
import { requireUser } from '@/auth/auth-guards';
import { ItemPage } from '@/components/work/ItemPage';

export const metadata: Metadata = { title: 'Work item' };

export default async function WorkItemPage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	return (
		<Suspense>
			<ItemPage id={decodeURIComponent(id)} />
		</Suspense>
	);
}
