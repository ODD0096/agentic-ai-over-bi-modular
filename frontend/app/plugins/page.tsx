import type { Metadata } from 'next';
import { Suspense } from 'react';
import { requireUser } from '@/auth/auth-guards';
import { PluginsView } from '@/components/pluginsPage/PluginsView';

export const metadata: Metadata = { title: 'Plugins' };

export default async function PluginsPage() {
	await requireUser();
	return (
		<Suspense>
			<PluginsView />
		</Suspense>
	);
}
