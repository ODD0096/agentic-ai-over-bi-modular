// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { queryOptions, type QueryClient } from '@tanstack/react-query';
import { queryKeys } from '@core/query/keys';
import type { Zone } from '@/types/zones';
import { zoneService } from './zones.service';

export const zoneQueries = {
	/**
	 * Keyed by the account the zones were read for: `zones` answers with what that user may see, so two accounts sharing a
	 * browser profile, or one signing out and another in, must not be shown each other's list. Works from both sides of a
	 * render (the service reaches the backend directly on a server and the gated route in the browser, and `uid` is sent
	 * either way), so the layout can prefetch exactly what the page then subscribes to.
	 */
	list: (userId: string) =>
		queryOptions({
			queryKey: queryKeys.zones.list(userId),
			queryFn: async (): Promise<Zone[]> => (await zoneService.list(userId)).data ?? [],
		}),
};

/**
 * Rewrites the zones held for a user, for a caller that has just written one and knows what changed.
 *
 * A read already in flight is cancelled first, because it would otherwise land after this and put back what it was told
 * before the write: a save that answers with no body falls back to invalidating this key, so a toggle clicked while that
 * refetch is still out is an ordinary sequence. Callers must await it, to have won the race before the next request starts.
 *
 * Splices only into a list that is actually held. There may be none: the page puts its read failure in a banner and leaves
 * Create above it, so a zone can be made while nothing has loaded. Updating an empty list would publish the one new zone as the
 * whole of them and take the failure banner down with it. Re-reading is the honest answer, and the write has already landed.
 */
export const patchZoneList = async (
	queryClient: QueryClient,
	userId: string,
	update: (zones: Zone[]) => Zone[],
): Promise<void> => {
	const key = queryKeys.zones.list(userId);
	await queryClient.cancelQueries({ queryKey: key });
	const held = queryClient.getQueryData<Zone[]>(key);
	if (held === undefined) {
		await queryClient.invalidateQueries({ queryKey: key });
		return;
	}
	queryClient.setQueryData(key, update(held));
};

/** Marks a user's zones stale, for a write whose result is not worth guessing. */
export const invalidateZoneList = (queryClient: QueryClient, userId: string): Promise<void> =>
	queryClient.invalidateQueries({ queryKey: queryKeys.zones.list(userId) });
