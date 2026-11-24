// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { authClient } from '@/auth/auth-client';
import { Role } from '@/enums/auth';
import type { UpdateUserInput, User } from '@/types/auth';
import { requests } from './requests';
import type { ResponseWithError } from './types';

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

export type ListResult = {
	users: ScopedUser[];
	error: string | null;
	platformAdmin: boolean;
	organisation: string | null;
};

export const usersApi = {
	// Scoped on the server (GET /api/tenancy/accounts, UI/UX audit AD4): an administrator sees their own
	// organisation's people; only a platform administrator may ask for every organisation, and must ask for it.
	list: async (scope: AccountScope = 'organisation'): Promise<ListResult> => {
		const result = await requests.get<ResponseWithError<AccountsResponse>>('tenancy/accounts', {
			scope,
		});
		if (result.error || !('accounts' in result)) {
			return {
				users: [],
				error: result.message ?? 'Failed to load users.',
				platformAdmin: false,
				organisation: null,
			};
		}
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

	update: (userId: string, data: UpdateUserInput) =>
		authClient.admin.updateUser({ userId, data }),

	remove: (userId: string) => authClient.admin.removeUser({ userId }),
};
