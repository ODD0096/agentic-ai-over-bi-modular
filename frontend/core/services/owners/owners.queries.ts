// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { queryOptions, type QueryClient } from '@tanstack/react-query';
import { queryKeys } from '@core/query/keys';
import type { Owner } from '@/types/owners';
import { ownerService } from './owners.service';

export const ownerQueries = {
	all: () =>
		queryOptions({
			queryKey: queryKeys.owners.all,
			queryFn: async (): Promise<Owner[]> => (await ownerService.list()).data ?? [],
			staleTime: 60_000,
		}),
};

/**
 * The owner directory for a detail page. The page only uses it to label the owner, so a failed directory request yields an
 * empty list instead of rejecting the object's own load.
 */
export const fetchOwnerDirectory = (queryClient: QueryClient): Promise<Owner[]> =>
	queryClient.fetchQuery(ownerQueries.all()).catch(() => []);

/** Drop the cached directory so an open picker refetches users and groups. */
export const invalidateOwners = (queryClient: QueryClient): Promise<void> =>
	queryClient.invalidateQueries({ queryKey: queryKeys.owners.all });
