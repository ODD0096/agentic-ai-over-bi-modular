import type { Metadata } from 'next';
import { requireUser } from '@/auth/auth-guards';

export const metadata: Metadata = { title: 'Dashboard' };

export default async function EclRiskLayout({ children }: { children: React.ReactNode }) {
	await requireUser();
	return children;
}
