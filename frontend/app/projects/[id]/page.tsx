import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { ProjectPage } from '@/components/work/Projects';

export const metadata: Metadata = { title: 'Workspace' };

export default async function OneProjectPage({ params }: { params: Promise<{ id: string }> }) {
	await requireUser();
	const { id } = await params;
	return <ProjectPage id={id} />;
}
