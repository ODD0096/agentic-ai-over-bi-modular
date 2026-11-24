import { Suspense } from 'react';
import { ForecastsView } from '@/components/predict/ForecastsView';

// The Forecast Explorer: the organisation's approved predictions (and, for its model team, exploratory ones).
export default function ForecastsPage() {
	return (
		<Suspense>
			<ForecastsView />
		</Suspense>
	);
}
