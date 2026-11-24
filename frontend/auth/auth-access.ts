// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { createAccessControl } from 'better-auth/plugins/access';
import { adminAc, defaultStatements } from 'better-auth/plugins/admin/access';
import { staticPolicy } from '@core/migration/access/policy';
import { applicationStatements } from '@core/migration/access/resources';
import { Role } from '@core/migration/access/roles';

// The permission vocabulary, the role enum and the checked policy live in core/migration/access (the policy file itself stays at
// auth/access.json, which the Python API's generator reads). The grants of each role:
const roleAccess = staticPolicy;

/**
 * Access-control statements + roles shared by the Better Auth server and client.
 * `admin` and `viewer` are the only roles. Their grants live in `access.json`,
 * which the Python API reads too when it expands a group's role; the matching
 * permission vocabulary is declared above to retain TypeScript's literal
 * action types. On top of that vocabulary we keep Better Auth's built-in
 * `user` / `session` resources (`defaultStatements`, and `adminAc.statements`
 * for the admin role). Those govern account administration and are not in the
 * shared file: a group does not grant them.
 *
 * Every protected API/page authorizes against these roles (see
 * `auth/permissions.ts`).
 *
 * Viewer is a subset. Reading and changing groups stay with admins, because a
 * group lists its members' names and emails. A viewer may read the catalog,
 * zones, tags, connections, glossary, prompts, and analyses, may use chat,
 * including saving a conversation, and may manage their own API tokens. Other
 * writes, and deleting a conversation, stay with admins.
 */
const statement = {
	...defaultStatements,
	...applicationStatements,
} as const;

export const ac = createAccessControl(statement);

export const roles = {
	[Role.Admin]: ac.newRole({
		...adminAc.statements,
		...roleAccess[Role.Admin],
	}),
	[Role.Viewer]: ac.newRole({
		...roleAccess[Role.Viewer],
	}),
};

/**
 * Shape accepted by a role's `authorize()` — a partial map of resource → the
 * actions being requested, e.g. `{ analytics: ['read'] }`. Both roles share the
 * same access-control statements, so either role's request type works.
 */
export type PermissionRequest = Parameters<(typeof roles)[Role.Admin]['authorize']>[0];
