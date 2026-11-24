// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import { Role } from '@core/migration/access';
import type { Invitation } from '@/types/invitation';

export type CreatedInvitation = {
	url: string;
	email: string;
	expires_at: string;
};

export const createInvitationService = (http: HttpClient) => ({
	list: () => http.get<{ invitations: Invitation[] }>(endpoints.invitations.list()),

	create: (input: { email: string; name?: string; role: Role }) =>
		http.post<CreatedInvitation>(endpoints.invitations.list(), input),

	resetPassword: (userId: string) =>
		http.post<CreatedInvitation>(endpoints.invitations.reset(), { userId }),

	accept: (token: string, password: string) =>
		http.post<{ email: string }>(endpoints.invitations.accept(token), { password }),

	remove: (id: string) => http.delete<{ id: string }>(endpoints.invitations.byId(id)),
});

export type InvitationService = ReturnType<typeof createInvitationService>;

export const invitationService = createInvitationService(appHttp);
