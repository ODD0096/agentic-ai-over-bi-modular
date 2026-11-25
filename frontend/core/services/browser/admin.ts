// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { legacyEndpoints } from '@config/api';
import { sendHttpRequest } from '@core/http/client';

export const adminBrowserService = {
	getDashboardAdmin: () =>
		sendHttpRequest(legacyEndpoints.admin.getDashboardAdmin(), { cache: 'no-store' }),
	listInvitations: () =>
		sendHttpRequest(legacyEndpoints.admin.listInvitations(), { cache: 'no-store' }),
	invite: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.admin.listInvitations(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	revokeInvitation: (email: string | number) =>
		sendHttpRequest(legacyEndpoints.admin.revokeInvitation(email), { method: 'DELETE' }),
	removeMember: (userId: string | number, body: unknown) =>
		sendHttpRequest(legacyEndpoints.admin.removeMember(userId), {
			method: 'DELETE',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	listProcessTemplates: () =>
		sendHttpRequest(legacyEndpoints.admin.listProcessTemplates(), { cache: 'no-store' }),
	getModuleWorkflows: (moduleId: string | number) =>
		sendHttpRequest(legacyEndpoints.admin.getModuleWorkflows(moduleId), { cache: 'no-store' }),
	getAiRefresh: () =>
		sendHttpRequest(legacyEndpoints.admin.getAiRefresh(), { cache: 'no-store' }),
	refreshAi: () => sendHttpRequest(legacyEndpoints.admin.getAiRefresh(), { method: 'POST' }),
	getOverview: () => sendHttpRequest(legacyEndpoints.admin.getOverview(), { cache: 'no-store' }),
	getSidekickTeam: () =>
		sendHttpRequest(legacyEndpoints.admin.getSidekickTeam(), { cache: 'no-store' }),
	listAgents: () => sendHttpRequest(legacyEndpoints.admin.listAgents(), { cache: 'no-store' }),
	getDataFeed: () => sendHttpRequest(legacyEndpoints.admin.getDataFeed(), { cache: 'no-store' }),
	refreshDataFeed: () => sendHttpRequest(legacyEndpoints.admin.getDataFeed(), { method: 'POST' }),
	getBrand: () => sendHttpRequest(legacyEndpoints.admin.getBrand(), { cache: 'no-store' }),
	saveBrand: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.admin.getBrand(), {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	extractBrand: (form: FormData) =>
		sendHttpRequest(legacyEndpoints.admin.extractBrand(), { method: 'POST', body: form }),
	saveSidekickSettings: (body: unknown) =>
		sendHttpRequest(legacyEndpoints.admin.saveSidekickSettings(), {
			method: 'PUT',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(body),
		}),
	listAgentDataObjects: () => sendHttpRequest(legacyEndpoints.admin.listAgentDataObjects()),
	listVersions: (query: string | URLSearchParams) =>
		sendHttpRequest(legacyEndpoints.admin.listVersions(query)),
	getAiGovernance: () =>
		sendHttpRequest(legacyEndpoints.admin.getAiGovernance(), { cache: 'no-store' }),
	listAiRuns: (filters: string | number) =>
		sendHttpRequest(legacyEndpoints.admin.listAiRuns(filters), { cache: 'no-store' }),
};
