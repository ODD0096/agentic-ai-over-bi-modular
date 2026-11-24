import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';

export const metadata: Metadata = { title: 'Tests' };

export default async function TestsLayout({ children }: { children: React.ReactNode }) {
	await requireUser();
	return children;
}
