import { Suspense } from 'react';
import { AdminPrompts } from '@/components/admin/AdminLibrary';

export default function AdminPromptsPage() {
	return (
		<Suspense>
			<AdminPrompts />
		</Suspense>
	);
}
