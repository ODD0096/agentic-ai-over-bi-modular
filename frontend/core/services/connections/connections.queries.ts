// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { queryOptions, type QueryClient } from '@tanstack/react-query';
import { queryKeys } from '@core/query/keys';
import type { Connection } from '@/types/connection';
import { connectionService } from './connections.service';

export const connectionQueries = {
	/** Not keyed by account, unlike zones: the list route strips credentials and answers every role the same. */
	list: () =>
		queryOptions({
			queryKey: queryKeys.connections.list(),
			queryFn: async (): Promise<Connection[]> => (await connectionService.list()).data ?? [],
		}),
};

/**
 * Rewrites the connections held, for a caller that has just written one: what the SSO toggle updates ahead of its response
 * and puts back when the write is refused, and what a delete drops the row through.
 *
 * A read already in flight is cancelled first, because it would otherwise land after this and put back what it was told
 * before the write: closing the connection wizard invalidates this key, so a toggle clicked while that refetch is still out is
 * an ordinary sequence. Callers must await it, to have won the race before the next request starts.
 *
 * Splices only into a list that is actually held, as the zone list does and for the same reason; the guard lives here rather
 * than depending on how some other file happens to render a failed read.
 */
export const patchConnectionList = async (
	queryClient: QueryClient,
	update: (connections: Connection[]) => Connection[],
): Promise<void> => {
	const key = queryKeys.connections.list();
	await queryClient.cancelQueries({ queryKey: key });
	const held = queryClient.getQueryData<Connection[]>(key);
	if (held === undefined) {
		await queryClient.invalidateQueries({ queryKey: key });
		return;
	}
	queryClient.setQueryData(key, update(held));
};

/**
 * Marks the connections stale. What the create/edit wizard calls: it answers with the one connection it wrote, while the list
 * also carries state the backend derives, so re-reading is the honest way to redraw it.
 */
export const invalidateConnectionList = (queryClient: QueryClient): Promise<void> =>
	queryClient.invalidateQueries({ queryKey: queryKeys.connections.list() });
