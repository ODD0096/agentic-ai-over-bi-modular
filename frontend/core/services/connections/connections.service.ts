// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import { ApiError } from '@core/http/errors';
import type { Connection, ConnectionInput } from '@/types/connection';
import type { ItemResponse, ListResponse } from '@core/services/types';

export type ConnectionTest = { success: true; schemas: string[] };

export const createConnectionService = (http: HttpClient) => ({
	list: () => http.get<ListResponse<Connection[]>>(endpoints.connections.list()),

	/** Whether the connections come from the environment rather than the catalog. */
	isEnvSource: () => http.get<boolean>(endpoints.connections.source()),

	create: (input: ConnectionInput) =>
		http.post<ItemResponse<Connection>>(endpoints.connections.list(), { connection: input }),

	/**
	 * Try a connection. The test also reports the connection's schemas (empty for connectors that don't enumerate them) so the
	 * UI can offer a schema picker. The backend can answer 200 with `success: false`; that is a failure here too.
	 */
	test: async (input: ConnectionInput, replacing?: string): Promise<ConnectionTest> => {
		const res = await http.post<{ success: boolean; schemas?: string[] }>(
			endpoints.connections.test(),
			{ connection: input, ...(replacing == null ? {} : { replacing }) },
		);
		if (res?.success !== true) throw new ApiError(422, 'http', 'Connection test failed.');
		return { success: true, schemas: res.schemas ?? [] };
	},

	/**
	 * Rewrites every setting except the connection's identity: `database` (which doubles as its name) and `type` come back as
	 * a 422 if they differ from the stored ones. Credentials left blank keep their stored value, since `list` strips them and
	 * the edit form has none to send back.
	 */
	update: (database: string, input: ConnectionInput) =>
		http.put<ItemResponse<Connection>>(endpoints.connections.byName(database), {
			connection: input,
		}),

	/** Narrow update: flips "authenticate as signed-in user" without re-sending credentials, so the page can toggle it inline. */
	setSsoFederation: (database: string, enabled: boolean) =>
		http.patch<ItemResponse<{ database_name: string; sso_federation: boolean }>>(
			endpoints.connections.ssoFederation(database),
			{ enabled },
		),

	delete: (database: string) =>
		http.delete<ItemResponse<{ database_name: string }>>(
			endpoints.connections.byName(database),
		),
});

export type ConnectionService = ReturnType<typeof createConnectionService>;

export const connectionService = createConnectionService(appHttp);
