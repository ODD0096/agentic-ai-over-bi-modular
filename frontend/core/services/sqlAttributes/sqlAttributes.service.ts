// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { CertificationStatus } from '@/enums/certification';
import type { SqlAttribute } from '@/types/terms';
import type { ItemResponse } from '@core/services/types';

export type SqlAttributeCreatePayload = {
	name: string;
	description: string;
	expression: string;
	term_id: string;
	source?: string;
	/** A user id or a group id. Null leaves the attribute unassigned. */
	owner_id?: string | null;
};

export type SqlAttributeValidatePayload = {
	expression: string;
	term_id?: string;
	attribute_id?: string;
};

export type SqlAttributePatchPayload = {
	name?: string;
	description?: string | null;
	certified?: boolean;
	/** A user id or a group id. Null clears the owner. */
	owner_id?: string | null;
};

export type SqlAttributePatchResult = ItemResponse<SqlAttribute> & {
	/** Owning term's aggregate status, recomputed server-side after the write. */
	term_certification: CertificationStatus | null;
};

export const createSqlAttributeService = (http: HttpClient) => ({
	get: (id: string) => http.get<ItemResponse<SqlAttribute>>(endpoints.sqlAttributes.byId(id)),

	validate: (payload: SqlAttributeValidatePayload) =>
		http.post<ItemResponse<{ valid: boolean; expression: string }>>(
			endpoints.sqlAttributes.validate(),
			payload,
		),

	create: (payload: SqlAttributeCreatePayload) =>
		http.post<ItemResponse<SqlAttribute>>(endpoints.sqlAttributes.list(), payload),

	update: (id: string, payload: SqlAttributeCreatePayload) =>
		http.put<ItemResponse<SqlAttribute>>(endpoints.sqlAttributes.byId(id), payload),

	patch: (id: string, payload: SqlAttributePatchPayload) =>
		http.patch<SqlAttributePatchResult>(endpoints.sqlAttributes.byId(id), payload),

	delete: (id: string) =>
		http.delete<ItemResponse<{ id: string }>>(endpoints.sqlAttributes.byId(id)),

	suggestDescription: (id: string) =>
		http.get<ItemResponse<string | null>>(endpoints.sqlAttributes.descriptionSuggestion(id)),
});

export type SqlAttributeService = ReturnType<typeof createSqlAttributeService>;

export const sqlAttributeService = createSqlAttributeService(appHttp);
