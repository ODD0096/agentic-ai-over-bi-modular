// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';

export type ApiToken = {
	id: string;
	name: string | null;
	/** First characters of the token, e.g. `auto_ontology_a1b2c3`: all the UI can show. */
	start: string | null;
	enabled: boolean;
	created_at: string;
	expires_at: string | null;
	last_request: string | null;
};

/** A freshly minted token: the only response that carries the secret itself. */
export type CreatedApiToken = ApiToken & { token: string };

export const createApiTokenService = (http: HttpClient) => ({
	list: () => http.get<ApiToken[]>(endpoints.apiTokens.list()),

	/** Omitting `expiresInDays` mints a non-expiring token. */
	create: (name: string, expiresInDays?: number) =>
		http.post<CreatedApiToken>(endpoints.apiTokens.list(), {
			name,
			expires_in_days: expiresInDays,
		}),

	revoke: (id: string) => http.delete<{ id: string }>(endpoints.apiTokens.byId(id)),
});

export type ApiTokenService = ReturnType<typeof createApiTokenService>;

export const apiTokenService = createApiTokenService(appHttp);
