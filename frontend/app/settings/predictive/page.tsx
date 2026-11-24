import { Suspense } from 'react';
import { ModelsView } from '@/components/predict/ModelsView';

// Admin → Predictive Intelligence → New predictions: discover, configure and test new predictions.
// The same screen as /models (the nav rail's Models), limited to building; its tabs live in this page's own URL.
export default function SettingsNewPredictionsPage() {
	return (
		<Suspense>
			<ModelsView area="studio" />
		</Suspense>
	);
}
