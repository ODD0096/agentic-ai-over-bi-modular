import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { requireUser } from '@/auth/auth-guards';
import { SpaceView } from '@/components/canvas/SpaceView';

export const metadata: Metadata = { title: 'Shared canvas' };

export default async function SpacePage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	const n = Number(id);
	if (!Number.isInteger(n) || n <= 0) notFound();
	return <SpaceView id={n} />;
}
