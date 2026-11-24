// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from 'vitest';
import access from '@/auth/access.json';
import { roles } from '@/auth/auth-access';
import { can } from './can';
import { getAccessPolicy, staticPolicy } from './policy';
import { Action, Resource, applicationStatements, type ResourceName } from './resources';
import { Role } from './roles';

describe('the policy', () => {
	it('is the shared file the backend reads, unchanged', () => {
		expect(staticPolicy[Role.Admin]).toEqual(access.admin);
		expect(staticPolicy[Role.Viewer]).toEqual(access.viewer);
	});

	it('is what getAccessPolicy answers today (the one place a backend fetcher will replace)', async () => {
		expect(await getAccessPolicy()).toBe(staticPolicy);
	});

	it('only grants actions the vocabulary knows', () => {
		for (const role of Object.values(Role)) {
			for (const [resource, actions] of Object.entries(staticPolicy[role])) {
				const known = applicationStatements[resource as ResourceName] as readonly string[];
				for (const action of actions as string[]) expect(known).toContain(action);
			}
		}
	});

	it('names every resource of the vocabulary once', () => {
		expect(Object.values(Resource).sort()).toEqual(Object.keys(applicationStatements).sort());
	});
});

describe('can', () => {
	it('answers exactly what the server answers, for every role, resource and action', () => {
		for (const role of Object.values(Role)) {
			for (const [resource, actions] of Object.entries(applicationStatements)) {
				for (const action of actions) {
					const request = { [resource]: [action] };
					const server = roles[role].authorize(request as never).success === true;
					expect(
						can(staticPolicy, role, request as never),
						`${role} ${resource}:${action}`,
					).toBe(server);
				}
			}
		}
	});

	it('requires every requested action (and, not or)', () => {
		expect(can(staticPolicy, Role.Viewer, { tag: [Action.Read] })).toBe(true);
		expect(can(staticPolicy, Role.Viewer, { tag: [Action.Read, Action.Manage] })).toBe(false);
		expect(can(staticPolicy, Role.Admin, { tag: [Action.Read, Action.Manage] })).toBe(true);
	});

	it('requires every requested resource', () => {
		expect(can(staticPolicy, Role.Viewer, { tag: [Action.Read], group: [Action.Read] })).toBe(
			false,
		);
	});

	it('lets nobody do anything without a known role, and allows an empty request', () => {
		expect(can(staticPolicy, undefined, { chat: [Action.Use] })).toBe(false);
		expect(can(staticPolicy, null, { chat: [Action.Use] })).toBe(false);
		expect(can(staticPolicy, 'owner', { chat: [Action.Use] })).toBe(false);
		expect(can(staticPolicy, Role.Viewer, {})).toBe(true);
	});

	it('keeps the rule the role file documents: a viewer reads groups never, manages only their own API tokens', () => {
		expect(can(staticPolicy, Role.Viewer, { [Resource.Group]: [Action.Read] })).toBe(false);
		expect(can(staticPolicy, Role.Viewer, { [Resource.ApiToken]: [Action.Manage] })).toBe(true);
	});
});
