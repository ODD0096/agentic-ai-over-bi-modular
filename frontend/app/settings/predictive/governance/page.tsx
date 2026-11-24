import { Suspense } from 'react';
import { ModelsView } from '@/components/predict/ModelsView';

// Admin → Predictive Intelligence → Governance & Monitoring: approvals, production monitoring, run tracking,
// forecast widgets for people, roles and the audit trail.
export default function SettingsGovernancePage() {
	return (
		<Suspense>
			<ModelsView area="govern" />
		</Suspense>
	);
}
