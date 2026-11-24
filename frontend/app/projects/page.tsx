import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { ProjectsList } from '@/components/work/Projects';

export const metadata: Metadata = { title: 'Workspaces' };

export default async function ProjectsPage() {
	await requireUser();
	return <ProjectsList />;
}
