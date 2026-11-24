// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { authClient } from '@/auth/auth-client';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import { Role } from '@core/migration/access';
import type { UpdateUserInput, User } from '@/types/auth';
import { plainError } from '@lib/failText';

/** `organisation`: the caller's own organisation (the default). `all`: the explicit platform view. */
export type AccountScope = 'organisation' | 'all';

/** One account as the backend lists it, with the organisation it belongs to. */
export type ScopedUser = User & { tenant_id: string | null; organisation: string | null };

type AccountsResponse = {
	scope: AccountScope;
	platform_admin: boolean;
	organisation: { tenant_id: string; display_name: string | null } | null;
	accounts: {
		id: string;
		name: string;
		email: string;
		role: string;
		tenant_id: string | null;
		organisation: string | null;
	}[];
};

/**
 * The accounts page's view of the list. The error is part of the result and `list` never throws: the page renders a partial
 * state from it (the table empty, a banner above it) in five places, rather than five `try/catch` around one read.
 */
export type ListResult = {
	users: ScopedUser[];
	error: string | null;
	platformAdmin: boolean;
	organisation: string | null;
};

const FAILED: ListResult = { users: [], error: null, platformAdmin: false, organisation: null };

export const createUserService = (http: HttpClient) => ({
	/**
	 * Scoped on the server (`GET /api/tenancy/accounts`, UI/UX audit AD4): an administrator sees their own organisation's
	 * people; only a platform administrator may ask for every organisation, and must ask for it.
	 */
	list: async (scope: AccountScope = 'organisation'): Promise<ListResult> => {
		let result: AccountsResponse | undefined;
		try {
			result = await http.get<AccountsResponse>(endpoints.tenancy.accounts(), {
				query: { scope },
			});
		} catch (failure) {
			return { ...FAILED, error: plainError(failure) || 'Failed to load users.' };
		}
		if (!result || !('accounts' in result))
			return { ...FAILED, error: 'Failed to load users.' };
		const users: ScopedUser[] = result.accounts.map((user) => ({
			id: user.id,
			name: user.name,
			email: user.email,
			role: (user.role as Role) ?? Role.Viewer,
			tenant_id: user.tenant_id,
			organisation: user.organisation,
		}));
		return {
			users,
			error: null,
			platformAdmin: result.platform_admin,
			organisation: result.organisation?.display_name ?? null,
		};
	},

	/** Through Better Auth: the SDK's own `{ data, error }` result. */
	update: (userId: string, data: UpdateUserInput) =>
		authClient.admin.updateUser({ userId, data }),

	remove: (userId: string) => authClient.admin.removeUser({ userId }),
});

export type UserService = ReturnType<typeof createUserService>;

export const userService = createUserService(appHttp);
