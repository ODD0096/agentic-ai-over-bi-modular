import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { PersonalView } from '@/components/personal/PersonalView';

export const metadata: Metadata = { title: 'Personalization' };

export default async function PersonalizePage() {
	await requireUser();
	return <PersonalView />;
}
