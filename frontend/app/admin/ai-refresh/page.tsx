import { redirect } from 'next/navigation';

// AI refresh moved to Admin → Governance → AI & Agent Governance → AI Refresh (a page-level tab); the old link keeps
// working. The screen, its API (/api/packs/admin/ai-refresh) and its scheduler are unchanged.
export default function AdminRefreshPage() {
	redirect('/admin/governance/ai-agents?tab=ai-refresh');
}
