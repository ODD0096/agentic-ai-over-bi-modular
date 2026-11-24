// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import access from '@/auth/access.json';
import {
	applicationStatements,
	type ApplicationRole,
	type ApplicationStatements,
} from './resources';
import { Role } from './roles';

/** Role, then what that role may do. */
export type AccessPolicy = Record<Role, ApplicationRole>;

/**
 * Check the shared JSON before narrowing its widened `string[]` values back to the literal permission vocabulary, so a misspelt
 * resource or action fails at start-up and not as a silent denial.
 */
const validateRoleAccess = (role: Role, roleAccess: Record<string, string[]>): ApplicationRole => {
	for (const [resource, actions] of Object.entries(roleAccess)) {
		const allowedActions = applicationStatements[resource as keyof ApplicationStatements];
		if (!allowedActions) {
			throw new Error(`Unknown permission resource "${resource}" for role "${role}"`);
		}
		for (const action of actions) {
			if (!(allowedActions as readonly string[]).includes(action)) {
				throw new Error(
					`Unknown action "${action}" for resource "${resource}" and role "${role}"`,
				);
			}
		}
	}
	return roleAccess as ApplicationRole;
};

/**
 * The policy bundled with the app: `auth/access.json`, which the Python API reads too when it expands a group's role (its
 * generator, `dev_tools/generate_permission_resource.py`, takes that file as the source of truth, so it stays where it is).
 */
export const staticPolicy: AccessPolicy = {
	[Role.Admin]: validateRoleAccess(Role.Admin, access.admin),
	[Role.Viewer]: validateRoleAccess(Role.Viewer, access.viewer),
};

/**
 * The one place the policy is obtained. Today it is the bundled file. When the backend serves the policy this becomes a service
 * call (`GET /api/access/policy`) and nothing that asks `can()` changes. See MIGRATION.md.
 */
export const getAccessPolicy = async (): Promise<AccessPolicy> => staticPolicy;
