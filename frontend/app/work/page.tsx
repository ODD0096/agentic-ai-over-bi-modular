import type { Metadata } from 'next';
import { Suspense } from 'react';
import { requireUser } from '@/auth/auth-guards';
import { WorkBoard } from '@/components/work/WorkBoard';

export const metadata: Metadata = { title: 'Work' };

export default async function WorkPage() {
	await requireUser();
	return (
		<Suspense>
			<WorkBoard />
		</Suspense>
	);
}
