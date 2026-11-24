import { ProcessDesigner } from '@/components/work/admin/ProcessStudio';

export default async function AdminProcessPage({ params }: { params: Promise<{ id: string }> }) {
	const { id } = await params;
	return <ProcessDesigner id={id} />;
}
