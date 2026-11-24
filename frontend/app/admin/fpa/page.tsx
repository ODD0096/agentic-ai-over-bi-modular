import { AdminFpa } from '@/components/admin/AdminFpa';
import { LegacyOrRedirect } from '@/components/packs/LegacyOrRedirect';

// Admin → FP&A settings: the Budgeting & FP&A module switch, its typed and versioned settings, and the data scopes.
// The admin layout lets administrators only; the API checks fpa:configure again on every call.
export default function AdminFpaPage() {
	return (
		<LegacyOrRedirect to="/admin/modules">
			<AdminFpa />
		</LegacyOrRedirect>
	);
}
