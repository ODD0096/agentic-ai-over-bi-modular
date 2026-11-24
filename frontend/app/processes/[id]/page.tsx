import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { ProcessPage } from '@/components/work/Projects';

export const metadata: Metadata = { title: 'Process' };

export default async function OneProcessPage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	return <ProcessPage id={id} />;
}
