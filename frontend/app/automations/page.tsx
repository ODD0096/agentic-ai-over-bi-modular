import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { AutomationsView } from '@/components/automation/AutomationsView';

export const metadata: Metadata = { title: 'Automations' };

export default async function AutomationsPage() {
	await requireUser();
	return <AutomationsView />;
}
