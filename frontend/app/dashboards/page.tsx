import { requireUser } from '@/auth/auth-guards';
import { ModuleTheme } from '@/core/theme/ModuleTheme';
import { FpaOverview } from '@/components/fpa/Overview';
import { AllDashboards } from '@/components/packs/AllDashboards';
import { getTenant } from '@/lib/tenant/server';
import { legacyFpaOn } from '@/lib/tenant/types';

// Dashboards: "All dashboards" comes first for every organisation (one card per dashboard, the toggle bar on top);
// the deprecated Budgeting & FP&A version of it shows only while the legacy experience is switched on.
export default async function DashboardsPage() {
	const session = await requireUser();
	const tenant = await getTenant(session.user.id);
	if (legacyFpaOn(tenant))
		return (
			<ModuleTheme module="budgeting_fpa">
				<FpaOverview />
			</ModuleTheme>
		);
	return <AllDashboards />;
}
