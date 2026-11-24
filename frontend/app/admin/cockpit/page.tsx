import { AdminCockpit } from '@/components/admin/AdminCockpit';
import { CockpitTabs } from '@/components/admin/CockpitTabs';

export default function AdminCockpitPage() {
	return (
		<>
			<CockpitTabs current="/admin/cockpit" />
			<AdminCockpit />
		</>
	);
}
