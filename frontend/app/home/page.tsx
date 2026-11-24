import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';
import { HomeCockpit } from '@/components/work/HomeCockpit';

export const metadata: Metadata = { title: 'AI Cockpit' };

export default async function HomePage() {
	await requireUser();
	return <HomeCockpit />;
}
