// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

export { Role, isRole } from './roles';
export {
	Action,
	Resource,
	applicationStatements,
	type ActionOf,
	type ApplicationRole,
	type ApplicationStatements,
	type PermissionRequest,
	type ResourceName,
} from './resources';
export { getAccessPolicy, staticPolicy, type AccessPolicy } from './policy';
export { can } from './can';
// `Can` and `useCan` need the browser session: import them from '@core/migration/access/useCan'.
