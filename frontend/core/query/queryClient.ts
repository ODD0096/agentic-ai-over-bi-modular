// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { QueryClient } from '@tanstack/react-query';
import { isApiError } from '@core/http/errors';

export const makeQueryClient = (): QueryClient =>
	new QueryClient({
		defaultOptions: {
			queries: {
				/**
				 * Data handed over by a server render would otherwise be refetched the moment it reached the browser: the
				 * default of 0 marks it stale on arrival, which would pay for the prefetch twice. A minute covers opening a
				 * page and the navigations that follow it. A write doesn't wait it out, since it invalidates its own key.
				 */
				staleTime: 60_000,
				/**
				 * Every read behind a query is permission-gated, and a refused one is refused the same way three times. One
				 * retry covers a dropped connection without turning a 403 into four requests, so a client error is not retried at all.
				 */
				retry: (failureCount, error) =>
					failureCount < 1 &&
					!(isApiError(error) && error.status >= 400 && error.status < 500),
			},
		},
	});

let browserQueryClient: QueryClient | undefined;

export const getQueryClient = (): QueryClient => {
	// A client per server render, so one request's data is never served to the next request's user. The browser keeps one
	// for the life of the tab: that cache *is* the shared store, and remaking it would empty it.
	if (typeof window === 'undefined') return makeQueryClient();
	browserQueryClient ??= makeQueryClient();
	return browserQueryClient;
};
