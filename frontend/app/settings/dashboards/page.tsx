import { redirect } from 'next/navigation';

// Settings → Dashboards was a second copy of Admin → Dashboards and access; one place now (error round, 20 Nov 2026).
export default function SettingsDashboardsPage() {
	redirect('/admin/dashboards');
}
