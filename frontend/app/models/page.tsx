import { Suspense } from 'react';
import { ModelsView } from '@/components/predict/ModelsView';

// The Model Governance Center: discover, configure, experiment, govern and monitor predictions.
export default function ModelsPage() {
	return (
		<Suspense>
			<ModelsView />
		</Suspense>
	);
}
