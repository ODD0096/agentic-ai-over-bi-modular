// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { getJson } from './tiles';

/** The one key and address a dashboard's figures are read under, so a prefetch and a visit share one cache entry. */
export function dashboardQuery<T>(
	id: string,
	period: string,
	filterValues: Record<string, string>,
) {
	const filters = new URLSearchParams(filterValues).toString();
	const url = `/api/packs/dashboards/${encodeURIComponent(id)}?${new URLSearchParams({ period, ...filterValues })}`;
	return {
		queryKey: ['packs', 'dashboard', id, period, filters],
		queryFn: () => getJson<T>(url),
	};
}

/**
 * Reads what the person is likely to click next, one request at a time while the browser is idle, once the
 * dashboard on screen has its figures: first the same dashboard in its other periods, then the dashboards either
 * side of it in the switcher, in this period. A click there then shows figures at once, and the API keeps them warm
 * for the next person too. Nothing is read on a data-saving connection, and a change of dashboard, period or
 * filters stops what is left of the round.
 */
export function usePrefetchLikelyNext({
	ready,
	dashId,
	period,
	filterValues,
	periods,
	dashboardIds,
}: {
	ready: boolean;
	dashId: string | undefined;
	period: string;
	filterValues: Record<string, string>;
	periods: string[];
	dashboardIds: string[];
}) {
	const qc = useQueryClient();
	const filters = new URLSearchParams(filterValues).toString();
	const periodsKey = periods.join(',');
	const idsKey = dashboardIds.join(',');
	useEffect(() => {
		if (!ready || !dashId || !period) return;
		const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
		if (conn?.saveData) return;
		const values = Object.fromEntries(new URLSearchParams(filters));
		const at = dashboardIds.indexOf(dashId);
		const nextUp: [string, string][] = [
			...periods.filter((p) => p !== period).map((p): [string, string] => [dashId, p]),
			...[dashboardIds[at + 1], dashboardIds[at - 1]]
				.filter((d): d is string => Boolean(d) && at >= 0)
				.map((d): [string, string] => [d, period]),
		];
		let stopped = false;
		let handle = 0;
		const idle = (fn: () => void) =>
			window.requestIdleCallback
				? window.requestIdleCallback(fn, { timeout: 2000 })
				: window.setTimeout(fn, 400);
		const step = (i: number) => {
			if (stopped || i >= nextUp.length) return;
			const [id, p] = nextUp[i];
			void qc.prefetchQuery(dashboardQuery(id, p, values)).finally(() => {
				if (!stopped) handle = idle(() => step(i + 1));
			});
		};
		handle = idle(() => step(0));
		return () => {
			stopped = true;
			(window.cancelIdleCallback ?? window.clearTimeout)(handle);
		};
		// periods and dashboardIds are read through their joined keys
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [qc, ready, dashId, period, filters, periodsKey, idsKey]);
}
