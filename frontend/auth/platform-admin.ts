// Who may administer accounts across organisations (review of 11 Nov 2026, S3; roadmap spec 0.3).
//
// The same rule as the backend's `tenancy.is_platform_admin`: the person's id is in PLATFORM_ADMIN_USER_IDS
// (comma-separated Better Auth user ids; ids, not emails, because an email can be changed by its owner) AND their
// role is exactly `admin`. Unset or empty: nobody (fail closed). An organisation's own administrator is not a
// platform administrator: they manage their people through the backend's organisation-scoped routes.
import { Role } from '@core/migration/access';

export const platformAdminIds = (): ReadonlySet<string> =>
	new Set(
		(process.env.PLATFORM_ADMIN_USER_IDS ?? '')
			.split(',')
			.map((s) => s.trim())
			.filter(Boolean),
	);

export const isPlatformAdmin = (user: { id: string; role?: string | null } | null | undefined): boolean =>
	!!user && user.role === Role.Admin && platformAdminIds().has(user.id);
