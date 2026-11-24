// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { endpoints } from '@config/api';
import { appHttp } from '@core/http/app';
import type { HttpClient } from '@core/http/client';
import type { Owner } from '@/types/owners';
import type { ListResponse } from '@core/services/types';

export const createOwnerService = (http: HttpClient) => ({
	/** Every user and every group, with the permissions of their role. */
	list: () => http.get<ListResponse<Owner[]>>(endpoints.owners.list()),
});

export type OwnerService = ReturnType<typeof createOwnerService>;

export const ownerService = createOwnerService(appHttp);
