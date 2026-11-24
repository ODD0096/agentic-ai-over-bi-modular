import type { Metadata } from 'next';
import { Suspense } from 'react';
import { DataOperations } from '@/components/dataOperations/DataOperations';

export const metadata: Metadata = {
	title: 'Data Operations',
};

// Admin → Data operations: administrators only (the admin layout checks it, the API again on every call)
export default function AdminDataOperationsPage() {
	return (
		<Suspense>
			<DataOperations />
		</Suspense>
	);
}
