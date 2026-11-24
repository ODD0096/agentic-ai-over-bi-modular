import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { DataModelView } from '@/components/dataModel/DataModelView';

export const metadata: Metadata = { title: 'Data model' };

export default async function DataModelPage() {
	await requireUser();
	return <DataModelView />;
}
