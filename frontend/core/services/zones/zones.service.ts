// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type {
	Zone,
	ZoneCreated,
	ZoneCreateInput,
	ZoneDetail,
	ZoneUpdateInput,
} from '@/types/zones';
import type { ItemResponse, ListResponse } from '@core/services/types';

export const createZoneService = (http: HttpClient) => ({
	list: (userId: string) =>
		http.get<ListResponse<Zone[]>>(endpoints.zones.list(), { query: { uid: userId } }),

	get: (zoneId: string, userId: string) =>
		http.get<ListResponse<ZoneDetail>>(endpoints.zones.byId(zoneId), {
			query: { uid: userId },
		}),

	create: (input: ZoneCreateInput) =>
		http.post<ItemResponse<ZoneCreated>>(endpoints.zones.list(), input),

	update: (zoneId: string, input: ZoneUpdateInput) =>
		http.patch<ItemResponse<ZoneDetail>>(endpoints.zones.byId(zoneId), input),

	delete: (zoneId: string) =>
		http.delete<ItemResponse<{ id: string }>>(endpoints.zones.byId(zoneId)),

	setEnabled: (zoneId: string, enabled: boolean, adminId: string) =>
		http.patch<ItemResponse<ZoneDetail>>(
			endpoints.zones.status(zoneId),
			{ enabled },
			{ query: { admin_uid: adminId } },
		),
});

export type ZoneService = ReturnType<typeof createZoneService>;

export const zoneService = createZoneService(appHttp);
