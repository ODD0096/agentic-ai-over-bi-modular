import { AdminMorningBrief } from '@/components/admin/AdminMorningBrief';
import { CockpitTabs } from '@/components/admin/CockpitTabs';

// Admin → Modules → AI Cockpit → Morning brief (a page-level tab of the AI Cockpit settings; the URL is unchanged).
export default function AdminMorningBriefPage() {
	return (
		<>
			<CockpitTabs current="/admin/morning-brief" />
			<AdminMorningBrief />
		</>
	);
}
