// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { Group, GroupWriteInput } from '@/types/groups';
import type { ItemResponse, ListResponse } from '@core/services/types';

export const createGroupService = (http: HttpClient) => ({
	/** Every group, ordered by name, with its members. */
	list: () => http.get<ListResponse<Group[]>>(endpoints.groups.list()),

	/** 409 when the name is taken; the error's `message` is the backend's own wording. */
	create: (input: GroupWriteInput) =>
		http.post<ItemResponse<Group>>(endpoints.groups.list(), input),

	/** Replace the fields that are sent. `user_ids` replaces membership; leaving it out leaves the members alone. */
	update: (groupId: string, input: GroupWriteInput) =>
		http.patch<ItemResponse<Group>>(endpoints.groups.byId(groupId), input),

	delete: (groupId: string) =>
		http.delete<ItemResponse<{ id: string }>>(endpoints.groups.byId(groupId)),
});

export type GroupService = ReturnType<typeof createGroupService>;

export const groupService = createGroupService(appHttp);
