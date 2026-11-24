import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { requireUser } from '@/auth/auth-guards';
import { PageView } from '@/components/canvas/PageView';

export const metadata: Metadata = { title: 'Page' };

export default async function CanvasPage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	const n = Number(id);
	if (!Number.isInteger(n) || n <= 0) notFound();
	return <PageView id={n} />;
}
