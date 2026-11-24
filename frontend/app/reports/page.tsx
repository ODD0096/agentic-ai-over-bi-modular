import { redirect } from 'next/navigation';

// Reports is a tab of Automations (owner, 12 Nov 2026); the old address leads there.
export default function ReportsPage() {
	redirect('/automations?tab=reports');
}
