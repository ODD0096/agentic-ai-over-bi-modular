import { OrgAccounts } from '@/components/admin/OrgAccounts';
import { DashboardsAdmin } from '@/components/packs/DashboardsAdmin';
import { requireAdmin } from '@/auth/auth-guards';

export default async function AdminPeoplePage() {
	const session = await requireAdmin();
	return (
		<>
			<div className="px-[clamp(14px,3vw,36px)] pt-[22px]">
				<OrgAccounts selfId={session.user.id} />
			</div>
			<DashboardsAdmin
				parts={['people', 'audit']}
				title="People"
				intro="Each person's business function decides which dashboards they see. Invite and remove people of your organisation under Accounts and invitations above."
			/>
		</>
	);
}
