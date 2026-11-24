import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { NewWorkflowPage } from '@/components/work/NewWorkflowWizard';

export const metadata: Metadata = { title: 'New workflow' };

export default async function NewProcessPage({
	searchParams,
}: {
	searchParams: Promise<{ project?: string }>;
}) {
	await requireUser();
	const { project } = await searchParams;
	return <NewWorkflowPage projectId={project} />;
}
