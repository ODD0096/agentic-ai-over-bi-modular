import { requireAdmin } from '@/auth/auth-guards';

// The admin console is for administrators only (the API checks it again on every call).
export default async function AdminLayout({ children }: { children: React.ReactNode }) {
	await requireAdmin();
	return children;
}
