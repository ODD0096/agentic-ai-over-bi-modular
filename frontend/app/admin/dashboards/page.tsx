import { DashboardsAdmin } from '@/components/packs/DashboardsAdmin';

export default function AdminDashboardsPage() {
	return <DashboardsAdmin parts={['organisation', 'dashboards', 'audit']} title="Dashboards and access" />;
}
