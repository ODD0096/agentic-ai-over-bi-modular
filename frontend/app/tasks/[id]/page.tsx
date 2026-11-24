import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { requireUser } from '@/auth/auth-guards';
import { TaskPage } from '@/components/tasks/TaskPage';

export const metadata: Metadata = { title: 'Task' };

export default async function TaskFullPage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	const n = Number(id);
	if (!Number.isInteger(n) || n <= 0) notFound();
	return <TaskPage id={n} />;
}
