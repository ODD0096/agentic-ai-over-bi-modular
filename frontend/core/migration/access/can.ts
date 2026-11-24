// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import type { AccessPolicy } from './policy';
import type { PermissionRequest } from './resources';
import { isRole } from './roles';

/**
 * Whether `role` may do everything in `request`. Every requested action on every requested resource must be granted, the same
 * "and" the server applies (`auth/permissions.ts`). An unknown or missing role may do nothing. An empty request is allowed.
 */
export const can = (
	policy: AccessPolicy,
	role: string | null | undefined,
	request: PermissionRequest,
): boolean => {
	if (!isRole(role)) return false;
	const granted = policy[role];
	return Object.entries(request).every(([resource, actions]) => {
		const allowed = (granted[resource as keyof typeof granted] ?? []) as readonly string[];
		return (actions as readonly string[]).every((action) => allowed.includes(action));
	});
};
